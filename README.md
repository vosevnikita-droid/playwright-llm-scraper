# AI Scraper Demo — Playwright + LLM Structuring

Demonstrates the **browser -> LLM -> validated JSON** pipeline that commands
$60-150/h on Upwork AI-scraping market.

## What it does

1. Playwright launches headless Chromium, navigates to books.toscrape.com
2. Page text extracted, sent to LLM (Claude 3.5 Haiku or GPT-4o-mini)
3. LLM returns JSON array of books
4. Pydantic v2 validates each item (price->float, rating word->int)
5. Final result printed as valid JSON

## Quick start

    pip install -r requirements.txt
    playwright install chromium
    export ANTHROPIC_API_KEY=sk-ant-...
    python scraper.py
    python scraper.py --pages 3
    python scraper.py --provider openai
    python scraper.py --output results.json

## Syntax check

    python -m py_compile scraper.py schema.py

## Example JSON output

    {
      "scraped_at": "2026-05-29T14:03:22+00:00",
      "target_site": "books.toscrape.com",
      "pages_scraped": 1,
      "total_books": 20,
      "pages": [
        {
          "source_url": "http://books.toscrape.com/",
          "page_number": 1,
          "total_books_on_page": 20,
          "books": [
            {
              "title": "A Light in the Attic",
              "price": 51.77,
              "rating": 3,
              "availability": "In stock",
              "url": null,
              "category": null
            }
          ]
        }
      ]
    }

## Polite scraping practices

| Practice | Detail |
|---|---|
| Realistic User-Agent | portfolio-demo-scraper/1.0 |
| Delay between pages | 1.2 seconds (POLITENESS_DELAY_S) |
| Timeout + retry | 3 retries, exponential back-off |
| Scoped extraction | Only section grid, not full DOM |
| Token cap | LLM input capped at 12 000 chars |

## Optional: playwright-stealth

Uncomment playwright-stealth in requirements.txt and add:

    from playwright_stealth import stealth_async
    await stealth_async(page)

after new_page(). Only needed for sites with active bot-detection.

## Target site rationale

books.toscrape.com chosen per task spec (escalation clause g).
Purpose-built training site, no anti-bot, implicit open-scraping policy.

## Assumptions [inference]

- LLM keys via env vars (no .env committed)
- url field is null on listing pages (detail URLs require second navigation pass)
- playwright-stealth optional here; activate for real commercial targets
