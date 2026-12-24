"""Integration tests for FastAPI endpoints with mocked Navigator and LLMProvider."""

import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_automation_service
from app.core.config import Settings
from app.core.exceptions import DomainNotAllowedError, ErrorCode
from app.main import create_app
from app.repositories.in_memory import InMemoryExecutionRepository
from app.schemas.automation import AutomationRequest
from app.schemas.browser import NavigationResult, PageContent
from app.services.automation_service import AutomationService
from app.services.export_service import ExportService


class FakeNavigator:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error

    async def navigate_and_capture(self, url: str) -> NavigationResult:
        if self.error is not None:
            raise self.error
        return NavigationResult(
            requested_url=url,
            final_url=url,
            http_status=200,
            duration_ms=12.5,
            content=PageContent(
                title="Books Demo",
                final_url=url,
                text="Sample Book £25.00 In stock",
                original_text_length=28,
                truncated=False,
            ),
        )


class FakeLLMProvider:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)

    @property
    def model_name(self) -> str:
        return "mock-gemini"

    async def generate_json(
        self,
        *,
        prompt: str,
        system_instruction: str,
        timeout_seconds: int = 30,
    ) -> str:
        return self._responses.pop(0)


def _build_client(service: AutomationService) -> TestClient:
    application = create_app()
    application.dependency_overrides[get_automation_service] = lambda: service
    return TestClient(application)


def test_root_and_health_endpoints() -> None:
    application = create_app()
    client = TestClient(application)

    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["docs"] == "/docs"

    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "ok"

    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    assert "/api/v1/automations" in openapi_resp.json()["paths"]


def test_create_and_retrieve_automation_success(tmp_path: Path) -> None:
    settings = Settings(allowed_domains="books.toscrape.com", max_pages_per_execution=5)
    repo = InMemoryExecutionRepository()
    provider = FakeLLMProvider(
        [
            json.dumps(
                {
                    "objective": "Extract books",
                    "fields": ["title", "price"],
                    "content_type": "catalog",
                    "strategy": "catalog_list",
                    "max_pages": 1,
                }
            ),
            json.dumps(
                {
                    "items": [
                        {
                            "data": {"title": "Sample Book", "price": "£25.00"},
                            "evidence": {"title": "Sample Book"},
                        }
                    ],
                    "warnings": [],
                }
            ),
        ]
    )
    service = AutomationService(
        settings=settings,
        repository=repo,
        llm_provider=provider,
        navigator=FakeNavigator(),  # type: ignore[arg-type]
        export_service=ExportService(tmp_path),
    )
    client = _build_client(service)

    create_resp = client.post(
        "/api/v1/automations",
        json={
            "url": "https://books.toscrape.com/",
            "instruction": "Extract books with title and price.",
            "fields": ["title", "price"],
            "output_formats": ["json", "csv", "xlsx"],
            "max_pages": 10,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    execution_id = created["execution_id"]
    assert created["status"] == "completed"
    assert created["item_count"] == 1
    assert created["items"][0]["data"]["title"] == "Sample Book"
    assert created["model"] == "mock-gemini"
    assert created["export_files"] == [
        f"{execution_id}.json",
        f"{execution_id}.csv",
        f"{execution_id}.xlsx",
    ]
    assert any("clamped" in w for w in created["warnings"])

    get_resp = client.get(f"/api/v1/automations/{execution_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["execution_id"] == execution_id

    for fmt in ("json", "csv", "xlsx"):
        export_resp = client.get(f"/api/v1/automations/{execution_id}/export?format={fmt}")
        assert export_resp.status_code == 200
        assert len(export_resp.content) > 0


def test_create_automation_maps_domain_not_allowed_to_403() -> None:
    settings = Settings(allowed_domains="books.toscrape.com")
    repo = InMemoryExecutionRepository()
    service = AutomationService(
        settings=settings,
        repository=repo,
        llm_provider=FakeLLMProvider([]),
        navigator=FakeNavigator(
            error=DomainNotAllowedError("Domain 'example.com' is not allowed.")
        ),  # type: ignore[arg-type]
    )
    client = _build_client(service)

    resp = client.post(
        "/api/v1/automations",
        json={"url": "https://example.com/", "instruction": "Extract data."},
    )
    assert resp.status_code == 403
    assert resp.json()["error_code"] == ErrorCode.DOMAIN_NOT_ALLOWED


def test_create_automation_without_llm_provider_returns_502() -> None:
    settings = Settings(allowed_domains="books.toscrape.com")
    repo = InMemoryExecutionRepository()
    service = AutomationService(
        settings=settings,
        repository=repo,
        llm_provider=None,
        navigator=FakeNavigator(),  # type: ignore[arg-type]
    )
    client = _build_client(service)

    resp = client.post(
        "/api/v1/automations",
        json={"url": "https://books.toscrape.com/", "instruction": "Extract data."},
    )
    assert resp.status_code == 502
    assert resp.json()["error_code"] == ErrorCode.LLM_PROVIDER_ERROR


def test_list_automations_returns_recent_first() -> None:
    settings = Settings(allowed_domains="books.toscrape.com")
    repo = InMemoryExecutionRepository()
    service = AutomationService(
        settings=settings,
        repository=repo,
        llm_provider=None,
        navigator=FakeNavigator(),  # type: ignore[arg-type]
    )
    client = _build_client(service)

    first = service.queue_automation(
        AutomationRequest(url="https://books.toscrape.com/", instruction="First")
    )
    second = service.queue_automation(
        AutomationRequest(url="https://books.toscrape.com/", instruction="Second")
    )

    resp = client.get("/api/v1/automations?limit=10")
    assert resp.status_code == 200
    ids = [record["execution_id"] for record in resp.json()]
    assert ids == [str(second.execution_id), str(first.execution_id)]

    limited = client.get("/api/v1/automations?limit=1")
    assert len(limited.json()) == 1


def test_get_unknown_execution_returns_404() -> None:
    settings = Settings()
    service = AutomationService(
        settings=settings,
        repository=InMemoryExecutionRepository(),
        llm_provider=None,
    )
    client = _build_client(service)

    resp = client.get(f"/api/v1/automations/{uuid4()}")
    assert resp.status_code == 404
