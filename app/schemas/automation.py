"""Pydantic contracts for the REST API automation endpoints."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.exceptions import ErrorCode
from app.schemas.extraction import ExtractedItem


class AutomationStatus(StrEnum):
    """Execution lifecycle statuses."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class OutputFormat(StrEnum):
    """Supported output formats (file export will be added in Phase 4)."""

    JSON = "json"
    CSV = "csv"
    XLSX = "xlsx"


class ErrorDetail(BaseModel):
    """Standardized error entry exposed by the API without internal details."""

    code: ErrorCode
    message: str


class AutomationRequest(BaseModel):
    """Client payload to create and run an extraction automation."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=2048)
    instruction: str = Field(min_length=1, max_length=2000)
    fields: list[str] = Field(default_factory=list, max_length=30)
    output_formats: list[OutputFormat] = Field(default_factory=lambda: [OutputFormat.JSON])
    max_pages: int = Field(default=1, ge=1, le=50)
    timeout_seconds: int = Field(default=30, ge=5, le=120)

    @field_validator("url", "instruction")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be empty.")
        return cleaned

    @field_validator("fields")
    @classmethod
    def normalize_fields(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for field_name in value:
            name = field_name.strip()
            if name and name not in cleaned:
                cleaned.append(name)
        return cleaned


class AutomationResponse(BaseModel):
    """Standardized execution record returned by the automation API."""

    execution_id: UUID
    status: AutomationStatus
    source_url: str
    final_url: str | None = None
    instruction: str
    items: list[ExtractedItem] = Field(default_factory=list)
    item_count: int = Field(default=0, ge=0)
    validation_status: str = "pending"
    model: str | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[ErrorDetail] = Field(default_factory=list)
    export_files: list[str] = Field(default_factory=list)
    started_at: datetime
    finished_at: datetime | None = None


class HealthResponse(BaseModel):
    """Response schema for the health check endpoint."""

    status: str = "ok"
    app_env: str
    version: str
