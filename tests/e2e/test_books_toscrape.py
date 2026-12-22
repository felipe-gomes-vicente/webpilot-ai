"""End-to-end test against the authorized demo site books.toscrape.com."""

import pytest

from app.browser.navigator import Navigator


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_navigate_books_toscrape_demo() -> None:
    navigator = Navigator(
        allowed_domains=["books.toscrape.com"],
        headless=True,
        timeout_ms=30_000,
        max_content_chars=30_000,
    )
    result = await navigator.navigate_and_capture("https://books.toscrape.com/")

    assert result.http_status == 200
    assert result.final_url.startswith("https://books.toscrape.com")
    assert "Books to Scrape" in result.content.title
    assert len(result.content.text) > 0
    assert len(result.content.books) > 0
    first_book = result.content.books[0]
    assert first_book.title
    assert first_book.price is not None
