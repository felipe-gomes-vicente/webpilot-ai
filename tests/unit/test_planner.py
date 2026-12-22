"""Unit tests for AIPlanner using a mock LLMProvider."""

import json

import pytest

from app.agents.planner import AIPlanner
from app.core.exceptions import DataValidationError, ErrorCode, LLMInvalidOutputError
from app.schemas.extraction import ExtractionStrategy


class FakeProvider:
    def __init__(self, response: str, model: str = "fake-model") -> None:
        self._response = response
        self._model = model
        self.calls: list[dict[str, str]] = []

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
        self.calls.append({"prompt": prompt, "system_instruction": system_instruction})
        return self._response


@pytest.mark.asyncio
async def test_planner_returns_valid_plan_and_clamps_max_pages() -> None:
    provider = FakeProvider(
        json.dumps(
            {
                "objective": "Extract books catalog",
                "fields": ["title", "price"],
                "content_type": "catalog",
                "strategy": "catalog_list",
                "max_pages": 999,
            }
        )
    )
    planner = AIPlanner(provider, max_pages_limit=5)
    plan = await planner.create_plan(
        instruction="Get books with title, price, and rating",
        requested_fields=["rating"],
    )

    assert plan.objective == "Extract books catalog"
    assert plan.strategy == ExtractionStrategy.CATALOG_LIST
    assert plan.max_pages == 5
    assert plan.fields == ["title", "price", "rating"]


@pytest.mark.asyncio
async def test_planner_rejects_empty_instruction() -> None:
    provider = FakeProvider("{}")
    planner = AIPlanner(provider)

    with pytest.raises(DataValidationError) as exc_info:
        await planner.create_plan(instruction="   ")
    assert exc_info.value.code == ErrorCode.VALIDATION_ERROR
    assert provider.calls == []


@pytest.mark.asyncio
async def test_planner_rejects_invalid_json() -> None:
    provider = FakeProvider("not json at all")
    planner = AIPlanner(provider)

    with pytest.raises(LLMInvalidOutputError) as exc_info:
        await planner.create_plan(instruction="Extract items")
    assert exc_info.value.code == ErrorCode.LLM_INVALID_OUTPUT


@pytest.mark.asyncio
async def test_planner_rejects_unknown_extra_fields() -> None:
    provider = FakeProvider(
        json.dumps(
            {
                "objective": "Extract books",
                "fields": ["title"],
                "content_type": "catalog",
                "strategy": "catalog_list",
                "max_pages": 1,
                "shell_command": "rm -rf /",
            }
        )
    )
    planner = AIPlanner(provider)

    with pytest.raises(DataValidationError) as exc_info:
        await planner.create_plan(instruction="Extract books")
    assert exc_info.value.code == ErrorCode.VALIDATION_ERROR
