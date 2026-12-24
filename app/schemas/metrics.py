"""Pydantic schema for operational and extraction quality metrics."""

from pydantic import BaseModel, Field


class MetricsResponse(BaseModel):
    """Aggregated metrics computed from persisted execution records."""

    total_executions: int = Field(ge=0)
    queued_count: int = Field(ge=0)
    running_count: int = Field(ge=0)
    completed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    success_rate: float | None = Field(default=None, ge=0.0, le=100.0)
    total_items_extracted: int = Field(ge=0)
    avg_items_per_completed: float | None = Field(default=None, ge=0.0)
    avg_duration_ms: float | None = Field(default=None, ge=0.0)
    p95_duration_ms: float | None = Field(default=None, ge=0.0)
    evidence_coverage_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    failures_by_category: dict[str, int] = Field(default_factory=dict)
