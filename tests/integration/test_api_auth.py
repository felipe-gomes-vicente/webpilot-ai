"""Integration tests for optional X-API-Key authentication."""

import secrets

from fastapi.testclient import TestClient

from app.api.dependencies import get_automation_service, get_cached_settings
from app.core.config import Settings
from app.core.exceptions import ErrorCode
from app.main import create_app
from app.repositories.in_memory import InMemoryExecutionRepository
from app.services.automation_service import AutomationService


def _build_client(api_key: str) -> TestClient:
    settings = Settings(api_key=api_key)
    service = AutomationService(
        settings=settings,
        repository=InMemoryExecutionRepository(),
    )
    application = create_app()
    application.dependency_overrides[get_cached_settings] = lambda: settings
    application.dependency_overrides[get_automation_service] = lambda: service
    return TestClient(application)


def test_endpoints_are_open_when_api_key_not_configured() -> None:
    client = _build_client("")
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/automations").status_code == 200


def test_protected_endpoints_require_valid_api_key_when_configured() -> None:
    expected_key = secrets.token_urlsafe(16)
    wrong_key = secrets.token_urlsafe(16)
    client = _build_client(expected_key)

    # Public routes stay accessible
    assert client.get("/").status_code == 200
    assert client.get("/api/v1/health").status_code == 200

    # Missing header -> 401
    missing = client.get("/api/v1/automations")
    assert missing.status_code == 401
    assert missing.json()["error_code"] == ErrorCode.UNAUTHORIZED

    # Wrong key -> 401
    wrong = client.get("/api/v1/automations", headers={"X-API-Key": wrong_key})
    assert wrong.status_code == 401
    assert wrong.json()["error_code"] == ErrorCode.UNAUTHORIZED

    # Valid key -> 200
    valid = client.get("/api/v1/automations", headers={"X-API-Key": expected_key})
    assert valid.status_code == 200
    assert valid.json() == []
