"""Integration tests for DOM 'next' link detection using local HTML fixtures."""

import pytest

from app.browser.browser_manager import BrowserManager
from app.browser.page_parser import parse_page


@pytest.mark.asyncio
async def test_parse_page_detects_next_link_from_li_next() -> None:
    html = """
    <html>
      <head><title>Page 1</title></head>
      <body>
        <p>Book list</p>
        <ul class="pager">
          <li class="next"><a href="catalogue/page-2.html">next</a></li>
        </ul>
      </body>
    </html>
    """
    async with BrowserManager(headless=True, timeout_ms=10_000) as manager:
        context, page = await manager.new_page()
        try:
            await page.set_content(html, wait_until="domcontentloaded")
            content = await parse_page(page)
        finally:
            await context.close()

    # page.url for set_content is about:blank, so urljoin keeps relative path or resolves cleanly
    assert content.next_url is not None
    assert "catalogue/page-2.html" in content.next_url


@pytest.mark.asyncio
async def test_parse_page_ignores_hash_and_javascript_next_links() -> None:
    html = """
    <html>
      <head><title>No Next</title></head>
      <body>
        <a rel="next" href="#section">next</a>
      </body>
    </html>
    """
    async with BrowserManager(headless=True, timeout_ms=10_000) as manager:
        context, page = await manager.new_page()
        try:
            await page.set_content(html, wait_until="domcontentloaded")
            content = await parse_page(page)
        finally:
            await context.close()

    assert content.next_url is None


@pytest.mark.asyncio
async def test_parse_page_detects_rel_next_link() -> None:
    html = """
    <html>
      <head><title>Rel Next</title></head>
      <body>
        <a rel="next" href="https://books.toscrape.com/catalogue/page-3.html">More</a>
      </body>
    </html>
    """
    async with BrowserManager(headless=True, timeout_ms=10_000) as manager:
        context, page = await manager.new_page()
        try:
            await page.set_content(html, wait_until="domcontentloaded")
            content = await parse_page(page)
        finally:
            await context.close()

    assert content.next_url == "https://books.toscrape.com/catalogue/page-3.html"
