"""Pydantic schemas for browser navigation and parsed page content."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class ExtractedBook(BaseModel):
    """Structured representation of a catalog item from books.toscrape.com."""

    title: str
    price: str | None = None
    availability: str | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    product_url: str | None = None


class HtmlTable(BaseModel):
    """Structured representation of an HTML table extracted from a page."""

    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)


class PageContent(BaseModel):
    """Parsed content captured from a loaded web page."""

    title: str
    final_url: str
    text: str
    original_text_length: int = Field(ge=0)
    truncated: bool = False
    books: list[ExtractedBook] = Field(default_factory=list)
    tables: list[HtmlTable] = Field(default_factory=list)
    next_url: str | None = None


class NavigationResult(BaseModel):
    """Complete result of a validated browser navigation step."""

    requested_url: str
    final_url: str
    http_status: int | None = None
    duration_ms: float = Field(ge=0)
    captured_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    content: PageContent
