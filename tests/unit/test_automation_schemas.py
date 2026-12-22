"""Unit tests for API automation request/response schemas."""

import pytest
from pydantic import ValidationError

from app.schemas.automation import AutomationRequest, OutputFormat


def test_automation_request_normalizes_and_deduplicates_fields() -> None:
    req = AutomationRequest(
        url="  https://books.toscrape.com/  ",
        instruction="  Extract books  ",
        fields=["title", " price ", "title", ""],
    )
    assert req.url == "https://books.toscrape.com/"
    assert req.instruction == "Extract books"
    assert req.fields == ["title", "price"]
    assert req.output_formats == [OutputFormat.JSON]


def test_automation_request_rejects_blank_url_or_instruction() -> None:
    with pytest.raises(ValidationError):
        AutomationRequest(url="   ", instruction="Extract books")

    with pytest.raises(ValidationError):
        AutomationRequest(url="https://books.toscrape.com/", instruction="   ")


def test_automation_request_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        AutomationRequest(
            url="https://books.toscrape.com/",
            instruction="Extract books",
            domain_allowlist=["evil.com"],  # type: ignore[call-arg]
        )
