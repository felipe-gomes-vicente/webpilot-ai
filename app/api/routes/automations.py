"""Automation REST endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse

from app.api.dependencies import get_automation_service, get_task_queue, verify_api_key
from app.core.exceptions import ErrorCode
from app.schemas.automation import AutomationRequest, AutomationResponse, OutputFormat
from app.services.automation_service import AutomationService
from app.services.export_service import MEDIA_TYPES
from app.workers.queue import RedisTaskQueue

router = APIRouter(
    prefix="/automations",
    tags=["automations"],
    dependencies=[Depends(verify_api_key)],
)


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
    "",
    response_model=list[AutomationResponse],
    summary="List automation executions (most recent first)",
)
async def list_automations(
    service: Annotated[AutomationService, Depends(get_automation_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AutomationResponse]:
    """Return recent executions for dashboards and history views."""
    return service.list_executions(limit=limit)


@router.post(
    "/async",
    response_model=AutomationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue an extraction automation for background execution",
)
async def create_automation_async(
    payload: AutomationRequest,
    background_tasks: BackgroundTasks,
    service: Annotated[AutomationService, Depends(get_automation_service)],
    task_queue: Annotated[RedisTaskQueue | None, Depends(get_task_queue)],
) -> AutomationResponse:
    """Enqueue an automation in Redis (when configured) or FastAPI BackgroundTasks."""
    record = service.queue_automation(payload)
    if task_queue is not None:
        task_queue.enqueue(record.execution_id, payload)
    else:
        background_tasks.add_task(service.execute_queued, record.execution_id, payload)
    return record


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


@router.get(
    "/{execution_id}/export",
    response_class=FileResponse,
    summary="Download an exported file for an execution",
)
async def download_export(
    execution_id: UUID,
    service: Annotated[AutomationService, Depends(get_automation_service)],
    export_format: Annotated[OutputFormat, Query(alias="format")] = OutputFormat.JSON,
) -> FileResponse:
    """Validate execution and return the requested export file safely."""
    record = service.get_execution(execution_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": ErrorCode.PAGE_NOT_AVAILABLE,
                "message": f"Execution '{execution_id}' was not found.",
            },
        )

    export_path = service.export_service.get_export_path(execution_id, export_format)
    if export_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error_code": ErrorCode.EXPORT_ERROR,
                "message": (
                    f"Export format '{export_format.value}' is not available "
                    f"for execution '{execution_id}'."
                ),
            },
        )

    return FileResponse(
        path=export_path,
        media_type=MEDIA_TYPES[export_format],
        filename=export_path.name,
    )
