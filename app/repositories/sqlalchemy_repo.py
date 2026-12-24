"""SQLAlchemy execution repository supporting PostgreSQL and SQLite."""

from uuid import UUID

from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.models.execution import ExecutionRecordModel
from app.schemas.automation import AutomationResponse, AutomationStatus, ErrorDetail
from app.schemas.extraction import ExtractedItem


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine with appropriate defaults for SQLite vs PostgreSQL."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, pool_pre_ping=True, connect_args=connect_args)


class SqlAlchemyExecutionRepository:
    """Persists AutomationResponse records using SQLAlchemy 2.0 sessions."""

    def __init__(self, database_url: str, *, engine: Engine | None = None) -> None:
        self.database_url = database_url
        self.engine = engine or create_db_engine(database_url)
        self._session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )

    @staticmethod
    def _to_schema(model: ExecutionRecordModel) -> AutomationResponse:
        return AutomationResponse(
            execution_id=UUID(model.execution_id),
            status=AutomationStatus(model.status),
            source_url=model.source_url,
            final_url=model.final_url,
            instruction=model.instruction,
            items=[ExtractedItem.model_validate(item) for item in model.items_json],
            item_count=model.item_count,
            validation_status=model.validation_status,
            model=model.model,
            warnings=list(model.warnings_json),
            errors=[ErrorDetail.model_validate(err) for err in model.errors_json],
            export_files=list(model.export_files_json),
            started_at=model.started_at,
            finished_at=model.finished_at,
        )

    def save(self, record: AutomationResponse) -> AutomationResponse:
        """Insert or update an execution record."""
        key = str(record.execution_id)
        items_payload = [item.model_dump(mode="json") for item in record.items]
        errors_payload = [err.model_dump(mode="json") for err in record.errors]

        with self._session_factory() as session:
            existing = session.get(ExecutionRecordModel, key)
            if existing is None:
                existing = ExecutionRecordModel(
                    execution_id=key,
                    status=record.status.value,
                    source_url=record.source_url,
                    final_url=record.final_url,
                    instruction=record.instruction,
                    items_json=items_payload,
                    item_count=record.item_count,
                    validation_status=record.validation_status,
                    model=record.model,
                    warnings_json=list(record.warnings),
                    errors_json=errors_payload,
                    export_files_json=list(record.export_files),
                    started_at=record.started_at,
                    finished_at=record.finished_at,
                )
                session.add(existing)
            else:
                existing.status = record.status.value
                existing.source_url = record.source_url
                existing.final_url = record.final_url
                existing.instruction = record.instruction
                existing.items_json = items_payload
                existing.item_count = record.item_count
                existing.validation_status = record.validation_status
                existing.model = record.model
                existing.warnings_json = list(record.warnings)
                existing.errors_json = errors_payload
                existing.export_files_json = list(record.export_files)
                existing.started_at = record.started_at
                existing.finished_at = record.finished_at

            session.commit()
            return self._to_schema(existing)

    def get(self, execution_id: UUID) -> AutomationResponse | None:
        """Fetch an execution record by UUID, or None if absent."""
        with self._session_factory() as session:
            model = session.get(ExecutionRecordModel, str(execution_id))
            if model is None:
                return None
            return self._to_schema(model)

    def list_all(self) -> list[AutomationResponse]:
        """Return all persisted execution records ordered by started_at descending."""
        stmt = select(ExecutionRecordModel).order_by(ExecutionRecordModel.started_at.desc())
        with self._session_factory() as session:
            models = session.scalars(stmt).all()
            return [self._to_schema(model) for model in models]
