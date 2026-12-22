"""Health check endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_cached_settings
from app.core.config import Settings
from app.schemas.automation import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    settings: Annotated[Settings, Depends(get_cached_settings)],
) -> HealthResponse:
    """Return service availability status."""
    return HealthResponse(status="ok", app_env=settings.app_env, version="0.1.0")
