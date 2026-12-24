"""Unit tests for pagination URL normalization and content hashing helpers."""

from app.browser.navigator import hash_page_text, normalize_url_for_dedup


def test_normalize_url_for_dedup_ignores_fragment_and_trailing_slash() -> None:
    url_a = "https://Books.ToScrape.com/catalogue/page-2.html/#top"
    url_b = "https://books.toscrape.com/catalogue/page-2.html"
    assert normalize_url_for_dedup(url_a) == normalize_url_for_dedup(url_b)


def test_normalize_url_for_dedup_preserves_query_string() -> None:
    url_a = "https://books.toscrape.com/list?page=1"
    url_b = "https://books.toscrape.com/list?page=2"
    assert normalize_url_for_dedup(url_a) != normalize_url_for_dedup(url_b)


def test_hash_page_text_detects_equal_and_different_content() -> None:
    assert hash_page_text("Page 1 content") == hash_page_text("Page 1 content")
    assert hash_page_text("Page 1 content") != hash_page_text("Page 2 content")
