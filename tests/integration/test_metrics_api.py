"""Integration tests for GET /api/v1/metrics endpoint."""

import secrets
from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.dependencies import get_automation_service, get_cached_settings
from app.core.config import Settings
from app.core.exceptions import ErrorCode
from app.main import create_app
from app.repositories.in_memory import InMemoryExecutionRepository
from app.schemas.automation import AutomationResponse, AutomationStatus, ErrorDetail
from app.services.automation_service import AutomationService


def test_metrics_endpoint_returns_aggregated_values_and_respects_auth() -> None:
    expected_key = secrets.token_urlsafe(16)
    settings = Settings(api_key=expected_key)
    repo = InMemoryExecutionRepository()
    repo.save(
        AutomationResponse(
            execution_id=uuid4(),
            status=AutomationStatus.FAILED,
            source_url="https://example.com/",
            instruction="Blocked",
            errors=[ErrorDetail(code=ErrorCode.DOMAIN_NOT_ALLOWED, message="not allowed")],
            started_at=datetime.now(UTC),
            finished_at=datetime.now(UTC),
        )
    )
    service = AutomationService(settings=settings, repository=repo)

    application = create_app()
    application.dependency_overrides[get_cached_settings] = lambda: settings
    application.dependency_overrides[get_automation_service] = lambda: service
    client = TestClient(application)

    assert client.get("/api/v1/metrics").status_code == 401

    resp = client.get("/api/v1/metrics", headers={"X-API-Key": expected_key})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_executions"] == 1
    assert data["failed_count"] == 1
    assert data["success_rate"] == 0.0
    assert data["failures_by_category"] == {"DOMAIN_NOT_ALLOWED": 1}
