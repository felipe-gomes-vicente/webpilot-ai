"""Integration tests for SqlAlchemyExecutionRepository and Alembic migrations."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic.config import Config

from alembic import command
from app.core.exceptions import ErrorCode
from app.repositories.sqlalchemy_repo import SqlAlchemyExecutionRepository
from app.schemas.automation import AutomationResponse, AutomationStatus, ErrorDetail
from app.schemas.extraction import ExtractedItem


def _run_migrations(database_url: str) -> None:
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_cfg, "head")


def test_alembic_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "migration_test.db"
    database_url = f"sqlite:///{db_path}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    assert db_path.is_file()


def test_sqlalchemy_repository_persists_and_updates_execution(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'repo_test.db'}"
    _run_migrations(database_url)

    repo = SqlAlchemyExecutionRepository(database_url)
    execution_id = uuid4()
    started_at = datetime.now(UTC)

    initial = AutomationResponse(
        execution_id=execution_id,
        status=AutomationStatus.RUNNING,
        source_url="https://books.toscrape.com/",
        instruction="Extract books",
        started_at=started_at,
    )
    repo.save(initial)

    loaded = repo.get(execution_id)
    assert loaded is not None
    assert loaded.status == AutomationStatus.RUNNING
    assert loaded.item_count == 0

    completed = initial.model_copy(
        update={
            "status": AutomationStatus.COMPLETED,
            "final_url": "https://books.toscrape.com/",
            "items": [
                ExtractedItem(
                    data={"title": "A Light in the Attic", "price": "£51.77"},
                    evidence={"title": "A Light in the Attic"},
                    source_url="https://books.toscrape.com/",
                    source_title="Books to Scrape",
                )
            ],
            "item_count": 1,
            "validation_status": "valid",
            "model": "gemini-2.5-flash",
            "warnings": ["sample warning"],
            "errors": [ErrorDetail(code=ErrorCode.EXPORT_ERROR, message="none")],
            "export_files": [f"{execution_id}.json"],
            "finished_at": datetime.now(UTC),
        }
    )
    repo.save(completed)

    reloaded = repo.get(execution_id)
    assert reloaded is not None
    assert reloaded.status == AutomationStatus.COMPLETED
    assert reloaded.item_count == 1
    assert reloaded.items[0].data["title"] == "A Light in the Attic"
    assert reloaded.model == "gemini-2.5-flash"
    assert reloaded.warnings == ["sample warning"]
    assert reloaded.errors[0].code == ErrorCode.EXPORT_ERROR
    assert reloaded.export_files == [f"{execution_id}.json"]

    all_records = repo.list_all()
    assert len(all_records) == 1
    assert all_records[0].execution_id == execution_id
    assert repo.get(uuid4()) is None
