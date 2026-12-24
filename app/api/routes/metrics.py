"""Operational and extraction quality metrics endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_automation_service, verify_api_key
from app.schemas.metrics import MetricsResponse
from app.services.automation_service import AutomationService
from app.services.metrics_service import compute_metrics

router = APIRouter(
    prefix="/metrics",
    tags=["metrics"],
    dependencies=[Depends(verify_api_key)],
)


@router.get(
    "",
    response_model=MetricsResponse,
    summary="Return aggregated execution and extraction quality metrics",
)
async def get_metrics(
    service: Annotated[AutomationService, Depends(get_automation_service)],
) -> MetricsResponse:
    """Compute live metrics from all persisted execution records."""
    return compute_metrics(service.repository.list_all())
