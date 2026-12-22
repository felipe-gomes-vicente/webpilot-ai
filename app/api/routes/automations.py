"""Automation REST endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import get_automation_service
from app.core.exceptions import ErrorCode
from app.schemas.automation import AutomationRequest, AutomationResponse
from app.services.automation_service import AutomationService

router = APIRouter(prefix="/automations", tags=["automations"])


@router.post(
    "",
    response_model=AutomationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and execute an extraction automation",
)
async def create_automation(
    payload: AutomationRequest,
    service: Annotated[AutomationService, Depends(get_automation_service)],
) -> AutomationResponse:
    """Validate URL, navigate, plan, extract structured data, and return the result."""
    return await service.run_automation(payload)


@router.get(
    "/{execution_id}",
    response_model=AutomationResponse,
    summary="Retrieve an automation execution by ID",
)
async def get_automation(
    execution_id: UUID,
    service: Annotated[AutomationService, Depends(get_automation_service)],
) -> AutomationResponse:
    """Return the stored status, metadata, and extracted items for an execution."""
    record = service.get_execution(execution_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": ErrorCode.PAGE_NOT_AVAILABLE,
                "message": f"Execution '{execution_id}' was not found.",
            },
        )
    return record
