"""Unit tests for LLMExtractor using a mock LLMProvider."""

import json

import pytest

from app.agents.extractor import LLMExtractor
from app.core.exceptions import DataValidationError, ErrorCode, LLMInvalidOutputError
from app.schemas.browser import PageContent
from app.schemas.extraction import ExtractionPlan, ExtractionStrategy


class SequenceFakeProvider:
    def __init__(self, responses: list[str], model: str = "fake-gemini") -> None:
        self._responses = list(responses)
        self._model = model
        self.prompts: list[str] = []

    @property
    def model_name(self) -> str:
        return self._model

    async def generate_json(
        self,
        *,
        prompt: str,
        system_instruction: str,
        timeout_seconds: int = 30,
    ) -> str:
        self.prompts.append(prompt)
        return self._responses.pop(0)


def _sample_plan() -> ExtractionPlan:
    return ExtractionPlan(
        objective="Extract books",
        fields=["title", "price", "availability"],
        content_type="catalog",
        strategy=ExtractionStrategy.CATALOG_LIST,
        max_pages=1,
    )


def _sample_page(*, truncated: bool = False) -> PageContent:
    return PageContent(
        title="Demo Catalog",
        final_url="https://books.toscrape.com/",
        text="A Light in the Attic £51.77",
        original_text_length=27,
        truncated=truncated,
    )


@pytest.mark.asyncio
async def test_extractor_fills_missing_fields_with_none_and_keeps_evidence() -> None:
    provider = SequenceFakeProvider(
        [
            json.dumps(
                {
                    "items": [
                        {
                            "data": {"title": "A Light in the Attic", "price": "£51.77"},
                            "evidence": {"title": "A Light in the Attic", "price": "£51.77"},
                        }
                    ],
                    "warnings": [],
                }
            )
        ]
    )
    extractor = LLMExtractor(provider)
    result = await extractor.extract(plan=_sample_plan(), page_content=_sample_page(truncated=True))

    assert result.validation_status == "valid"
    assert result.retries_used == 0
    assert result.model == "fake-gemini"
    assert result.truncated is True
    assert len(result.items) == 1
    assert result.items[0].data["availability"] is None
    assert result.items[0].evidence["price"] == "£51.77"
    assert result.items[0].source_url == "https://books.toscrape.com/"
    assert any("truncated" in warning.lower() for warning in result.warnings)


@pytest.mark.asyncio
async def test_extractor_retries_once_on_invalid_json_and_succeeds() -> None:
    valid_payload = json.dumps(
        {
            "items": [
                {
                    "data": {
                        "title": "Tipping the Velvet",
                        "price": "£53.74",
                        "availability": "In stock",
                    },
                    "evidence": {},
                }
            ],
            "warnings": [],
        }
    )
    provider = SequenceFakeProvider(["invalid-json", valid_payload])
    extractor = LLMExtractor(provider, max_correction_retries=1)

    result = await extractor.extract(plan=_sample_plan(), page_content=_sample_page())

    assert result.retries_used == 1
    assert len(provider.prompts) == 2
    assert "previous_validation_error" in provider.prompts[1]
    assert result.items[0].data["title"] == "Tipping the Velvet"


@pytest.mark.asyncio
async def test_extractor_fails_after_exhausting_retries() -> None:
    provider = SequenceFakeProvider(["{bad", "{still_bad"])
    extractor = LLMExtractor(provider, max_correction_retries=1)

    with pytest.raises(LLMInvalidOutputError) as exc_info:
        await extractor.extract(plan=_sample_plan(), page_content=_sample_page())
    assert exc_info.value.code == ErrorCode.LLM_INVALID_OUTPUT
    assert len(provider.prompts) == 2


@pytest.mark.asyncio
async def test_extractor_rejects_schema_violation_with_validation_error() -> None:
    provider = SequenceFakeProvider([json.dumps({"unexpected_key": []})])
    extractor = LLMExtractor(provider, max_correction_retries=0)

    with pytest.raises(DataValidationError) as exc_info:
        await extractor.extract(plan=_sample_plan(), page_content=_sample_page())
    assert exc_info.value.code == ErrorCode.VALIDATION_ERROR
