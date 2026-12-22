"""In-memory repository for execution records (Phase 3 MVP before PostgreSQL)."""

from uuid import UUID

from app.schemas.automation import AutomationResponse


class InMemoryExecutionRepository:
    """Stores AutomationResponse records in memory keyed by execution_id."""

    def __init__(self) -> None:
        self._records: dict[UUID, AutomationResponse] = {}

    def save(self, record: AutomationResponse) -> AutomationResponse:
        """Persist or update an execution record."""
        self._records[record.execution_id] = record
        return record

    def get(self, execution_id: UUID) -> AutomationResponse | None:
        """Retrieve an execution record by UUID, or None if not found."""
        return self._records.get(execution_id)

    def list_all(self) -> list[AutomationResponse]:
        """Return all stored execution records."""
        return list(self._records.values())
