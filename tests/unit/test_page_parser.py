"""Unit tests for pure text/rating parsing helpers."""

import pytest

from app.browser.page_parser import normalize_whitespace, parse_rating_class, truncate_text


def test_normalize_whitespace_removes_blank_lines_and_extra_spaces() -> None:
    raw = "  Hello   world  \n\n\t  Foo\t\tbar  \n   "
    assert normalize_whitespace(raw) == "Hello world\nFoo bar"


def test_truncate_text_no_truncation() -> None:
    result, original_len, truncated = truncate_text("abc", 10)
    assert result == "abc"
    assert original_len == 3
    assert truncated is False


def test_truncate_text_applies_limit_explicitly() -> None:
    result, original_len, truncated = truncate_text("abcdefghij", 4)
    assert result == "abcd"
    assert original_len == 10
    assert truncated is True


@pytest.mark.parametrize(
    ("class_attr", "expected"),
    [
        ("star-rating One", 1),
        ("star-rating Two", 2),
        ("star-rating Three", 3),
        ("star-rating Four", 4),
        ("star-rating Five", 5),
        ("star-rating Unknown", None),
        (None, None),
    ],
)
def test_parse_rating_class(class_attr: str | None, expected: int | None) -> None:
    assert parse_rating_class(class_attr) == expected
