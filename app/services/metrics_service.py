"""Pure metrics aggregation service."""

import math
from collections import Counter
from collections.abc import Sequence

from app.schemas.automation import AutomationResponse, AutomationStatus
from app.schemas.metrics import MetricsResponse


def _percentile(sorted_values: Sequence[float], pct: float) -> float | None:
    if not sorted_values:
        return None
    idx = max(0, min(len(sorted_values) - 1, math.ceil(pct * len(sorted_values)) - 1))
    return round(sorted_values[idx], 2)


def compute_metrics(records: Sequence[AutomationResponse]) -> MetricsResponse:
    """Compute success rate, latency, failure categories, and extraction metrics."""
    status_counts: Counter[AutomationStatus] = Counter()
    failures_by_category: Counter[str] = Counter()
    durations_ms: list[float] = []
    total_items = 0
    total_non_null_fields = 0
    fields_with_evidence = 0

    for record in records:
        status_counts[record.status] += 1
        total_items += record.item_count

        if record.status == AutomationStatus.COMPLETED and record.finished_at is not None:
            elapsed_ms = (record.finished_at - record.started_at).total_seconds() * 1000
            if elapsed_ms >= 0:
                durations_ms.append(elapsed_ms)

        if record.status == AutomationStatus.FAILED:
            if record.errors:
                for error in record.errors:
                    failures_by_category[str(error.code)] += 1
            else:
                failures_by_category["UNKNOWN"] += 1

        for item in record.items:
            for field_name, value in item.data.items():
                if value is not None:
                    total_non_null_fields += 1
                    if item.evidence.get(field_name):
                        fields_with_evidence += 1

    completed = status_counts[AutomationStatus.COMPLETED]
    failed = status_counts[AutomationStatus.FAILED]
    terminal = completed + failed

    success_rate = round((completed / terminal) * 100, 2) if terminal > 0 else None
    avg_items = round(total_items / completed, 2) if completed > 0 else None

    durations_ms.sort()
    avg_duration = round(sum(durations_ms) / len(durations_ms), 2) if durations_ms else None
    p95_duration = _percentile(durations_ms, 0.95)

    evidence_coverage = (
        round((fields_with_evidence / total_non_null_fields) * 100, 2)
        if total_non_null_fields > 0
        else None
    )

    return MetricsResponse(
        total_executions=len(records),
        queued_count=status_counts[AutomationStatus.QUEUED],
        running_count=status_counts[AutomationStatus.RUNNING],
        completed_count=completed,
        failed_count=failed,
        success_rate=success_rate,
        total_items_extracted=total_items,
        avg_items_per_completed=avg_items,
        avg_duration_ms=avg_duration,
        p95_duration_ms=p95_duration,
        evidence_coverage_pct=evidence_coverage,
        failures_by_category=dict(sorted(failures_by_category.items())),
    )
