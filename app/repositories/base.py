"""Repository protocol for automation execution persistence."""

from typing import Protocol
from uuid import UUID

from app.schemas.automation import AutomationResponse


class ExecutionRepository(Protocol):
    """Contract shared by in-memory and SQLAlchemy execution repositories."""

    def save(self, record: AutomationResponse) -> AutomationResponse:
        """Persist or update an execution record."""
        ...

    def get(self, execution_id: UUID) -> AutomationResponse | None:
        """Retrieve an execution record by UUID, or None if not found."""
        ...

    def list_all(self) -> list[AutomationResponse]:
        """Return all stored execution records."""
        ...
