"""
Pydantic schemas for structured book data extracted from books.toscrape.com.
The LLM layer maps raw HTML/text into these models, giving us typed, validated JSON.
"""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field, field_validator


class BookItem(BaseModel):
    """A single book record as extracted and structured by the LLM."""

    title: str = Field(..., description="Full book title")
    price: float = Field(..., description="Price in GBP (numeric, no currency symbol)")
    rating: int = Field(..., ge=1, le=5, description="Star rating 1-5")
    availability: str = Field(..., description="'In stock' or 'Out of stock'")
    url: Optional[str] = Field(None, description="Absolute URL to the book detail page")
    category: Optional[str] = Field(None, description="Category/genre if available")

    @field_validator("price", mode="before")
    @classmethod
    def parse_price(cls, v: object) -> float:
        """Strip currency symbols and whitespace before coercing to float."""
        if isinstance(v, str):
            cleaned = v.strip().lstrip("£$€").replace(",", "")
            return float(cleaned)
        return float(v)  # type: ignore[arg-type]

    @field_validator("rating", mode="before")
    @classmethod
    def normalise_rating(cls, v: object) -> int:
        """Accept both integer and word-form ratings ('One', 'Two', ...)."""
        word_map = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        }
        if isinstance(v, str):
            lower = v.strip().lower()
            if lower in word_map:
                return word_map[lower]
            return int(lower)
        return int(v)  # type: ignore[arg-type]


class ScrapedPage(BaseModel):
    """One page worth of book results."""

    source_url: str = Field(..., description="URL that was scraped")
    page_number: int = Field(..., ge=1)
    total_books_on_page: int = Field(..., ge=0)
    books: list[BookItem]


class ScrapeResult(BaseModel):
    """Top-level container for a full scrape run (potentially multiple pages)."""

    scraped_at: str = Field(..., description="ISO-8601 timestamp of the run")
    target_site: str = Field(..., description="Hostname of the target site")
    pages_scraped: int = Field(..., ge=0)
    total_books: int = Field(..., ge=0)
    pages: list[ScrapedPage]
