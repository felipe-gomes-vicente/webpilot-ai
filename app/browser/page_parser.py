"""DOM extraction helpers for visible text, demo catalog items, and HTML tables."""

import re
from urllib.parse import urljoin

from playwright.async_api import Page

from app.schemas.browser import ExtractedBook, HtmlTable, PageContent

_RATING_MAP: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}


def normalize_whitespace(text: str) -> str:
    """Collapse repeated whitespace while keeping line breaks readable."""
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def truncate_text(text: str, max_chars: int) -> tuple[str, int, bool]:
    """Truncate text explicitly to max_chars, returning (result, original_len, truncated)."""
    original_len = len(text)
    if original_len <= max_chars:
        return text, original_len, False
    return text[:max_chars], original_len, True


def parse_rating_class(class_attr: str | None) -> int | None:
    """Parse star-rating word class (e.g. 'star-rating Three') into an integer 1..5."""
    if not class_attr:
        return None
    for token in class_attr.lower().split():
        if token in _RATING_MAP:
            return _RATING_MAP[token]
    return None


async def extract_visible_text(page: Page) -> str:
    """Extract clean visible body text excluding scripts, styles, and noscript."""
    raw_text: str = await page.evaluate(
        """() => {
            const clone = document.body ? document.body.cloneNode(true) : null;
            if (!clone) return '';
            for (const el of clone.querySelectorAll('script, style, noscript')) {
                el.remove();
            }
            return clone.innerText || clone.textContent || '';
        }"""
    )
    return normalize_whitespace(raw_text)


async def extract_books_catalog(page: Page, base_url: str) -> list[ExtractedBook]:
    """Extract demo book cards (books.toscrape.com layout) deterministically."""
    raw_items: list[dict[str, str | None]] = await page.evaluate(
        """() => {
            const cards = document.querySelectorAll('article.product_pod');
            return Array.from(cards).map((card) => {
                const link = card.querySelector('h3 a');
                const price = card.querySelector('.price_color');
                const availability = card.querySelector('.instock.availability');
                const rating = card.querySelector('p.star-rating');
                return {
                    title: link
                        ? (link.getAttribute('title') || link.textContent || '').trim()
                        : '',
                    price: price ? (price.textContent || '').trim() : null,
                    availability: availability ? (availability.textContent || '').trim() : null,
                    rating_class: rating ? rating.getAttribute('class') : null,
                    href: link ? link.getAttribute('href') : null,
                };
            });
        }"""
    )

    books: list[ExtractedBook] = []
    for item in raw_items:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        href = item.get("href")
        product_url = urljoin(base_url, href) if href else None
        availability = item.get("availability")
        if availability is not None:
            availability = normalize_whitespace(availability) or None
        books.append(
            ExtractedBook(
                title=title,
                price=item.get("price") or None,
                availability=availability,
                rating=parse_rating_class(item.get("rating_class")),
                product_url=product_url,
            )
        )
    return books


async def extract_tables(page: Page) -> list[HtmlTable]:
    """Extract structured rows and headers from HTML tables on the page."""
    raw_tables: list[dict[str, list[str] | list[list[str]]]] = await page.evaluate(
        """() => {
            const tables = document.querySelectorAll('table');
            return Array.from(tables).map((table) => {
                const headerCells = Array.from(table.querySelectorAll('thead th'));
                const headers = headerCells.map((th) => (th.textContent || '').trim());
                const bodyRows = Array.from(table.querySelectorAll('tbody tr'));
                const rowEls = bodyRows.length > 0
                    ? bodyRows
                    : Array.from(table.querySelectorAll('tr'));
                const rows = rowEls
                    .map((tr) => Array.from(tr.querySelectorAll('th, td'))
                        .map((cell) => (cell.textContent || '').trim()))
                    .filter((row) => row.length > 0);
                return { headers, rows };
            });
        }"""
    )
    return [
        HtmlTable(headers=list(t["headers"]), rows=[list(r) for r in t["rows"]])
        for t in raw_tables
        if t["headers"] or t["rows"]
    ]


async def extract_next_page_url(page: Page, base_url: str) -> str | None:
    """Detect an explicit 'next' pagination link in the DOM and resolve it to an absolute URL."""
    href: str | None = await page.evaluate(
        """() => {
            const selectors = [
                'a[rel="next"]',
                'li.next a[href]',
                'a.next[href]',
            ];
            for (const selector of selectors) {
                const el = document.querySelector(selector);
                if (el && el.getAttribute('href')) {
                    return el.getAttribute('href').trim();
                }
            }
            const candidates = Array.from(document.querySelectorAll('a[href]'));
            for (const link of candidates) {
                const label = (link.textContent || '').trim().toLowerCase();
                if (label === 'next' || label === 'next page' || label === 'próxima') {
                    return link.getAttribute('href').trim();
                }
            }
            return null;
        }"""
    )
    if not href or href.startswith("#") or href.lower().startswith("javascript:"):
        return None
    return urljoin(base_url, href)


async def parse_page(page: Page, *, max_content_chars: int = 30_000) -> PageContent:
    """Capture title, final URL, truncated text, books, tables, and next pagination link."""
    title = (await page.title()).strip()
    final_url = page.url
    raw_text = await extract_visible_text(page)
    text, original_length, truncated = truncate_text(raw_text, max_content_chars)
    books = await extract_books_catalog(page, final_url)
    tables = await extract_tables(page)
    next_url = await extract_next_page_url(page, final_url)

    return PageContent(
        title=title,
        final_url=final_url,
        text=text,
        original_text_length=original_length,
        truncated=truncated,
        books=books,
        tables=tables,
        next_url=next_url,
    )
