"""Integration tests for BrowserManager and page_parser using local HTML fixtures."""

import pytest

from app.browser.browser_manager import BrowserManager
from app.browser.navigator import Navigator
from app.browser.page_parser import parse_page
from app.core.exceptions import DomainNotAllowedError, UnsafeDestinationError

FIXTURE_HTML = """
<!doctype html>
<html>
  <head>
    <title>Fixture Catalog</title>
    <style>body { color: black; }</style>
  </head>
  <body>
    <script>window.__ignored = "secret";</script>
    <h1>Demo Books</h1>
    <article class="product_pod">
      <h3><a href="catalogue/a-light_1/index.html" title="A Light in the Attic">A Light...</a></h3>
      <p class="star-rating Three"></p>
      <p class="price_color">£51.77</p>
      <p class="instock availability">In stock</p>
    </article>
    <article class="product_pod">
      <h3><a href="catalogue/tipping_2/index.html" title="Tipping the Velvet">Tipping...</a></h3>
      <p class="star-rating One"></p>
      <p class="price_color">£53.74</p>
      <p class="instock availability">In stock</p>
    </article>
    <table>
      <thead>
        <tr><th>Name</th><th>Value</th></tr>
      </thead>
      <tbody>
        <tr><td>Item A</td><td>10</td></tr>
        <tr><td>Item B</td><td>20</td></tr>
      </tbody>
    </table>
  </body>
</html>
"""


@pytest.mark.asyncio
async def test_parse_page_extracts_text_books_and_tables() -> None:
    async with BrowserManager(headless=True, timeout_ms=10_000) as manager:
        context, page = await manager.new_page()
        try:
            await page.set_content(FIXTURE_HTML, wait_until="domcontentloaded")
            content = await parse_page(page, max_content_chars=500)
        finally:
            await context.close()

    assert content.title == "Fixture Catalog"
    assert "Demo Books" in content.text
    assert "secret" not in content.text
    assert "color: black" not in content.text
    assert content.truncated is False

    assert len(content.books) == 2
    assert content.books[0].title == "A Light in the Attic"
    assert content.books[0].price == "£51.77"
    assert content.books[0].availability == "In stock"
    assert content.books[0].rating == 3
    assert content.books[1].rating == 1

    assert len(content.tables) == 1
    assert content.tables[0].headers == ["Name", "Value"]
    assert content.tables[0].rows == [["Item A", "10"], ["Item B", "20"]]


@pytest.mark.asyncio
async def test_navigator_blocks_disallowed_and_private_urls_before_launch() -> None:
    navigator = Navigator(allowed_domains=["books.toscrape.com"])

    with pytest.raises(DomainNotAllowedError):
        await navigator.navigate_and_capture("https://example.com/")

    with pytest.raises(UnsafeDestinationError):
        await navigator.navigate_and_capture("http://127.0.0.1:8000/")
