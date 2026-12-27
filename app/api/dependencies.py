"""FastAPI dependency providers."""

import asyncio
import hmac
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Security
from fastapi.security import APIKeyHeader

from app.core.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError
from app.providers.base import LLMProvider
from app.providers.gemini import GeminiProvider
from app.repositories.base import ExecutionRepository
from app.repositories.in_memory import InMemoryExecutionRepository
from app.repositories.sqlalchemy_repo import SqlAlchemyExecutionRepository
from app.services.automation_service import AutomationService
from app.services.export_service import ExportService
from app.workers.queue import RedisTaskQueue


@lru_cache(maxsize=1)
def get_cached_settings() -> Settings:
    """Return a cached Settings instance for the application lifecycle."""
    return get_settings()


@lru_cache(maxsize=1)
def get_execution_repository() -> ExecutionRepository:
    """Return SQLAlchemy repository when DATABASE_URL is set, otherwise in-memory."""
    settings = get_cached_settings()
    if settings.database_url.strip():
        return SqlAlchemyExecutionRepository(settings.database_url.strip())
    return InMemoryExecutionRepository()


def get_llm_provider() -> LLMProvider | None:
    """Build GeminiProvider when GEMINI_API_KEY is configured, otherwise return None."""
    settings = get_cached_settings()
    if not settings.gemini_api_key.strip():
        return None
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
    )


def get_export_service() -> ExportService:
    """Return an ExportService pointing to the configured EXPORT_DIR."""
    return ExportService(get_cached_settings().export_dir)


_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(
    settings: Annotated[Settings, Depends(get_cached_settings)],
    provided_key: Annotated[str | None, Security(_api_key_header)] = None,
) -> None:
    """Enforce constant-time X-API-Key validation when API_KEY is configured."""
    expected_key = settings.api_key.strip()
    if not expected_key:
        return
    if not provided_key or not hmac.compare_digest(provided_key.strip(), expected_key):
        raise UnauthorizedError("Missing or invalid X-API-Key header.")


@lru_cache(maxsize=1)
def get_task_queue() -> RedisTaskQueue | None:
    """Return a RedisTaskQueue when REDIS_URL is configured, otherwise None."""
    settings = get_cached_settings()
    if not settings.redis_url.strip():
        return None
    return RedisTaskQueue(
        redis_url=settings.redis_url.strip(),
        queue_name=settings.redis_queue_name,
    )


@lru_cache(maxsize=1)
def get_browser_semaphore() -> asyncio.Semaphore:
    """Return a process-wide semaphore bounding concurrent Chromium instances."""
    return asyncio.Semaphore(get_cached_settings().max_concurrent_browsers)


def get_automation_service() -> AutomationService:
    """Construct an AutomationService with configured dependencies."""
    return AutomationService(
        settings=get_cached_settings(),
        repository=get_execution_repository(),
        llm_provider=get_llm_provider(),
        export_service=get_export_service(),
        browser_semaphore=get_browser_semaphore(),
    )
