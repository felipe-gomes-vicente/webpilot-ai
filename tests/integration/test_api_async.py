"""Integration tests for async background execution (202 Accepted + polling)."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.dependencies import get_automation_service, get_task_queue
from app.core.config import Settings
from app.core.exceptions import DomainNotAllowedError, ErrorCode
from app.main import create_app
from app.repositories.in_memory import InMemoryExecutionRepository
from app.schemas.browser import NavigationResult, PageContent
from app.services.automation_service import AutomationService
from app.services.export_service import ExportService
from app.workers.queue import QueuedJob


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
            duration_ms=5.0,
            content=PageContent(
                title="Async Books",
                final_url=url,
                text="Async Book £19.99",
                original_text_length=17,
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


def test_async_automation_returns_202_and_completes(tmp_path: Path) -> None:
    settings = Settings(allowed_domains="books.toscrape.com")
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
                            "data": {"title": "Async Book", "price": "£19.99"},
                            "evidence": {"title": "Async Book"},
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

    resp = client.post(
        "/api/v1/automations/async",
        json={
            "url": "https://books.toscrape.com/",
            "instruction": "Extract books.",
            "fields": ["title", "price"],
            "output_formats": ["json"],
        },
    )
    assert resp.status_code == 202
    queued = resp.json()
    assert queued["status"] == "queued"
    execution_id = queued["execution_id"]

    # FastAPI TestClient executes BackgroundTasks before returning control
    get_resp = client.get(f"/api/v1/automations/{execution_id}")
    assert get_resp.status_code == 200
    completed = get_resp.json()
    assert completed["status"] == "completed"
    assert completed["item_count"] == 1
    assert completed["items"][0]["data"]["title"] == "Async Book"
    assert completed["export_files"] == [f"{execution_id}.json"]


def test_async_automation_records_failed_status_on_error(tmp_path: Path) -> None:
    settings = Settings(allowed_domains="books.toscrape.com")
    repo = InMemoryExecutionRepository()
    service = AutomationService(
        settings=settings,
        repository=repo,
        llm_provider=FakeLLMProvider([]),
        navigator=FakeNavigator(
            error=DomainNotAllowedError("Domain 'example.com' is not allowed.")
        ),  # type: ignore[arg-type]
        export_service=ExportService(tmp_path),
    )
    client = _build_client(service)

    resp = client.post(
        "/api/v1/automations/async",
        json={"url": "https://example.com/", "instruction": "Extract data."},
    )
    assert resp.status_code == 202
    execution_id = resp.json()["execution_id"]

    get_resp = client.get(f"/api/v1/automations/{execution_id}")
    assert get_resp.status_code == 200
    failed = get_resp.json()
    assert failed["status"] == "failed"
    assert failed["errors"][0]["code"] == ErrorCode.DOMAIN_NOT_ALLOWED


def test_async_automation_enqueues_to_redis_when_configured(tmp_path: Path) -> None:
    settings = Settings(allowed_domains="books.toscrape.com")
    repo = InMemoryExecutionRepository()
    enqueued: list[QueuedJob] = []

    class FakeQueue:
        def enqueue(self, execution_id, request):  # type: ignore[no-untyped-def]
            job = QueuedJob(execution_id=execution_id, request=request)
            enqueued.append(job)
            return job

    service = AutomationService(
        settings=settings,
        repository=repo,
        llm_provider=FakeLLMProvider([]),
        navigator=FakeNavigator(),  # type: ignore[arg-type]
        export_service=ExportService(tmp_path),
    )
    application = create_app()
    application.dependency_overrides[get_automation_service] = lambda: service
    application.dependency_overrides[get_task_queue] = FakeQueue
    client = TestClient(application)

    resp = client.post(
        "/api/v1/automations/async",
        json={"url": "https://books.toscrape.com/", "instruction": "Extract books."},
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["status"] == "queued"
    assert len(enqueued) == 1
    assert str(enqueued[0].execution_id) == data["execution_id"]

    # Must stay queued because the external worker has not consumed it yet
    get_resp = client.get(f"/api/v1/automations/{data['execution_id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "queued"
