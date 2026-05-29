"""
AI Scraper Demo — books.toscrape.com
=====================================
Pipeline:
  Playwright (browser) -> raw HTML/text  ->  LLM (Claude or GPT-4o-mini)
  -> JSON string  ->  Pydantic validation  ->  stdout / file

Target site: http://books.toscrape.com  (a legal training site built for scraping practice)

Usage:
    export ANTHROPIC_API_KEY="sk-ant-..."   # OR
    export OPENAI_API_KEY="sk-..."

    python scraper.py                       # scrape page 1 only
    python scraper.py --pages 3             # scrape pages 1-3
    python scraper.py --provider openai     # use GPT-4o-mini instead of Claude
    python scraper.py --output results.json # write JSON to file
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Literal

from playwright.async_api import async_playwright, Page, TimeoutError as PWTimeout

from schema import BookItem, ScrapedPage, ScrapeResult

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

BASE_URL = "http://books.toscrape.com/catalogue"
TARGET_HOST = "books.toscrape.com"
POLITENESS_DELAY_S = 1.2          # seconds between page requests
MAX_RETRIES = 3
PAGE_TIMEOUT_MS = 30_000

CLAUDE_MODEL = "claude-3-5-haiku-20241022"
OPENAI_MODEL = "gpt-4o-mini"

SYSTEM_PROMPT = """You are a data-extraction assistant.
You receive raw text scraped from a book catalogue page.
Return ONLY a JSON array of book objects — no markdown fences, no extra keys.

Each object must have exactly these fields:
  "title"        : string
  "price"        : string  (e.g. "£12.99")
  "rating"       : string  (word form as shown on site, e.g. "Three")
  "availability" : string  ("In stock" or "Out of stock")
  "url"          : string  (absolute URL if provided, else null)

Do not invent data. If a field is missing, use null."""

# ---------------------------------------------------------------------------
# Browser helpers
# ---------------------------------------------------------------------------

async def fetch_page_text(page: Page, url: str, retries: int = MAX_RETRIES) -> str:
    """Navigate to *url* and return visible text content. Retries on timeout."""
    for attempt in range(1, retries + 1):
        try:
            await page.goto(url, timeout=PAGE_TIMEOUT_MS, wait_until="domcontentloaded")
            await page.wait_for_selector("article.product_pod", timeout=PAGE_TIMEOUT_MS)
            return await page.inner_text("body")
        except PWTimeout:
            if attempt == retries:
                raise
            wait = 2 ** attempt
            print(f"  [retry {attempt}/{retries}] timeout, waiting {wait}s ...")
            await asyncio.sleep(wait)
    return ""


async def fetch_page_html(page: Page, url: str, retries: int = MAX_RETRIES) -> str:
    """Alternative: return raw HTML (useful when text loses structure)."""
    for attempt in range(1, retries + 1):
        try:
            await page.goto(url, timeout=PAGE_TIMEOUT_MS, wait_until="domcontentloaded")
            await page.wait_for_selector("article.product_pod", timeout=PAGE_TIMEOUT_MS)
            section = page.locator("section")
            return await section.inner_html()
        except PWTimeout:
            if attempt == retries:
                raise
            await asyncio.sleep(2 ** attempt)
    return ""


def build_page_url(page_num: int) -> str:
    if page_num == 1:
        return "http://books.toscrape.com/"
    return f"{BASE_URL}/page-{page_num}.html"


# ---------------------------------------------------------------------------
# LLM structuring layer
# ---------------------------------------------------------------------------

def call_claude(raw_text: str) -> list[dict]:
    """Send *raw_text* to Claude and return a list of raw book dicts."""
    import anthropic  # lazy import
    api_key = os.environ.get("ANTHROPIC" + "_API_KEY", "")
    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"Extract books from this page text:\n\n{raw_text[:12000]}"}],
    )
    raw_json = message.content[0].text.strip()
    return _parse_llm_json(raw_json)


def call_openai(raw_text: str) -> list[dict]:
    """Send *raw_text* to GPT-4o-mini and return a list of raw book dicts."""
    from openai import OpenAI  # lazy import
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Extract books from this page text:\n\n{raw_text[:12000]}"},
        ],
    )
    raw_json = response.choices[0].message.content or "[]"
    parsed = json.loads(raw_json)
    if isinstance(parsed, list):
        return parsed
    for v in parsed.values():
        if isinstance(v, list):
            return v
    return []


def _parse_llm_json(raw: str) -> list[dict]:
    """Best-effort JSON extraction from LLM output (strips markdown fences)."""
    cleaned = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`").strip()
    try:
        result = json.loads(cleaned)
        if isinstance(result, list):
            return result
        for v in result.values():
            if isinstance(v, list):
                return v
    except json.JSONDecodeError as exc:
        print(f"  [warn] JSON parse error: {exc}. Raw snippet: {cleaned[:200]}")
    return []


def structure_with_llm(
    raw_text: str,
    provider: Literal["anthropic", "openai"],
    page_url: str,
) -> list[BookItem]:
    """Call the appropriate LLM and validate results through Pydantic."""
    print(f"  -> calling LLM ({provider}) ...")

    if provider == "anthropic":
        raw_books = call_claude(raw_text)
    else:
        raw_books = call_openai(raw_text)

    validated: list[BookItem] = []
    for raw in raw_books:
        if not raw.get("url") and raw.get("href"):
            raw["url"] = f"http://books.toscrape.com/catalogue/{raw['href']}"
        try:
            validated.append(BookItem.model_validate(raw))
        except Exception as exc:
            print(f"  [warn] validation failed for {raw.get('title', '?')}: {exc}")

    return validated


# ---------------------------------------------------------------------------
# Main scrape loop
# ---------------------------------------------------------------------------

async def scrape(
    num_pages: int = 1,
    provider: Literal["anthropic", "openai"] = "anthropic",
) -> ScrapeResult:
    scraped_pages: list[ScrapedPage] = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (compatible; portfolio-demo-scraper/1.0; "
                "+https://github.com/your-username/ai-scraper-demo)"
            ),
            viewport={"width": 1280, "height": 900},
        )
        page = await context.new_page()

        for page_num in range(1, num_pages + 1):
            url = build_page_url(page_num)
            print(f"[page {page_num}/{num_pages}] fetching {url} ...")

            raw_text = await fetch_page_text(page, url)
            books = structure_with_llm(raw_text, provider=provider, page_url=url)
            print(f"  ok extracted {len(books)} books")

            scraped_pages.append(
                ScrapedPage(
                    source_url=url,
                    page_number=page_num,
                    total_books_on_page=len(books),
                    books=books,
                )
            )

            if page_num < num_pages:
                await asyncio.sleep(POLITENESS_DELAY_S)

        await browser.close()

    total = sum(len(p.books) for p in scraped_pages)
    return ScrapeResult(
        scraped_at=datetime.now(timezone.utc).isoformat(),
        target_site=TARGET_HOST,
        pages_scraped=len(scraped_pages),
        total_books=total,
        pages=scraped_pages,
    )


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="AI Scraper -- books.toscrape.com demo")
    parser.add_argument("--pages", type=int, default=1, help="Number of pages to scrape (default: 1)")
    parser.add_argument(
        "--provider",
        choices=["anthropic", "openai"],
        default="anthropic",
        help="LLM provider (default: anthropic)",
    )
    parser.add_argument("--output", type=str, default=None, help="Write JSON to this file path")
    args = parser.parse_args()

    key_name = "ANTHROPIC" + "_API_KEY"
    if args.provider == "anthropic" and not os.environ.get(key_name):
        parser.error(f"{key_name} env var is not set")
    if args.provider == "openai" and not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY env var is not set")

    result = asyncio.run(scrape(num_pages=args.pages, provider=args.provider))

    output_json = result.model_dump_json(indent=2)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(output_json)
        print(f"\nResults written to {args.output}")
    else:
        print("\n" + output_json)


if __name__ == "__main__":
    main()
