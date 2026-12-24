"""Unit tests for compute_metrics aggregation logic."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.core.exceptions import ErrorCode
from app.schemas.automation import AutomationResponse, AutomationStatus, ErrorDetail
from app.schemas.extraction import ExtractedItem
from app.services.metrics_service import compute_metrics


def test_compute_metrics_empty() -> None:
    result = compute_metrics([])
    assert result.total_executions == 0
    assert result.success_rate is None
    assert result.avg_duration_ms is None
    assert result.p95_duration_ms is None
    assert result.evidence_coverage_pct is None
    assert result.failures_by_category == {}


def test_compute_metrics_mixed_records() -> None:
    base = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    records = [
        AutomationResponse(
            execution_id=uuid4(),
            status=AutomationStatus.COMPLETED,
            source_url="https://books.toscrape.com/",
            instruction="Extract books",
            items=[
                ExtractedItem(
                    data={"title": "Book 1", "price": "£10.00", "rating": None},
                    evidence={"title": "Book 1"},
                    source_url="https://books.toscrape.com/",
                    source_title="Books",
                )
            ],
            item_count=1,
            started_at=base,
            finished_at=base + timedelta(milliseconds=1000),
        ),
        AutomationResponse(
            execution_id=uuid4(),
            status=AutomationStatus.COMPLETED,
            source_url="https://books.toscrape.com/",
            instruction="Extract books",
            items=[],
            item_count=3,
            started_at=base,
            finished_at=base + timedelta(milliseconds=3000),
        ),
        AutomationResponse(
            execution_id=uuid4(),
            status=AutomationStatus.FAILED,
            source_url="https://example.com/",
            instruction="Blocked",
            errors=[ErrorDetail(code=ErrorCode.DOMAIN_NOT_ALLOWED, message="blocked")],
            started_at=base,
            finished_at=base + timedelta(milliseconds=50),
        ),
        AutomationResponse(
            execution_id=uuid4(),
            status=AutomationStatus.FAILED,
            source_url="http://127.0.0.1/",
            instruction="Blocked",
            errors=[ErrorDetail(code=ErrorCode.UNSAFE_DESTINATION, message="ssrf")],
            started_at=base,
            finished_at=base + timedelta(milliseconds=20),
        ),
        AutomationResponse(
            execution_id=uuid4(),
            status=AutomationStatus.QUEUED,
            source_url="https://books.toscrape.com/",
            instruction="Waiting",
            started_at=base,
        ),
    ]

    result = compute_metrics(records)
    assert result.total_executions == 5
    assert result.queued_count == 1
    assert result.running_count == 0
    assert result.completed_count == 2
    assert result.failed_count == 2
    assert result.success_rate == 50.0
    assert result.total_items_extracted == 4
    assert result.avg_items_per_completed == 2.0
    assert result.avg_duration_ms == 2000.0
    assert result.p95_duration_ms == 3000.0
    assert result.evidence_coverage_pct == 50.0
    assert result.failures_by_category == {
        "DOMAIN_NOT_ALLOWED": 1,
        "UNSAFE_DESTINATION": 1,
    }
