"""Unit tests for ExportService (JSON, CSV, XLSX generation and validation)."""

import csv
import json
from pathlib import Path
from uuid import uuid4

from openpyxl import load_workbook

from app.schemas.automation import OutputFormat
from app.schemas.extraction import ExtractedItem
from app.services.export_service import ExportService


def _sample_items() -> list[ExtractedItem]:
    return [
        ExtractedItem(
            data={"title": "A Light in the Attic", "price": "£51.77", "rating": 3},
            evidence={"title": "A Light in the Attic"},
            source_url="https://books.toscrape.com/",
            source_title="Books to Scrape",
        ),
        ExtractedItem(
            data={"title": "Tipping the Velvet", "price": "£53.74", "rating": None},
            evidence={},
            source_url="https://books.toscrape.com/",
            source_title="Books to Scrape",
        ),
    ]


def test_export_service_generates_readable_json_csv_and_xlsx(tmp_path: Path) -> None:
    service = ExportService(tmp_path)
    execution_id = uuid4()
    items = _sample_items()

    files = service.export_items(
        execution_id=execution_id,
        items=items,
        formats=[OutputFormat.JSON, OutputFormat.CSV, OutputFormat.XLSX, OutputFormat.JSON],
    )

    assert files == [
        f"{execution_id}.json",
        f"{execution_id}.csv",
        f"{execution_id}.xlsx",
    ]

    # Validate JSON
    json_path = service.get_export_path(execution_id, OutputFormat.JSON)
    assert json_path is not None
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["execution_id"] == str(execution_id)
    assert payload["item_count"] == 2
    assert payload["items"][0]["data"]["title"] == "A Light in the Attic"
    assert payload["items"][1]["data"]["rating"] is None

    # Validate CSV
    csv_path = service.get_export_path(execution_id, OutputFormat.CSV)
    assert csv_path is not None
    with csv_path.open("r", encoding="utf-8", newline="") as file_obj:
        rows = list(csv.DictReader(file_obj))
    assert len(rows) == 2
    assert rows[0]["title"] == "A Light in the Attic"
    assert rows[0]["price"] == "£51.77"
    assert rows[1]["rating"] == ""

    # Validate XLSX
    xlsx_path = service.get_export_path(execution_id, OutputFormat.XLSX)
    assert xlsx_path is not None
    workbook = load_workbook(xlsx_path)
    sheet = workbook.active
    assert sheet is not None
    values = list(sheet.iter_rows(values_only=True))
    assert len(values) == 3
    assert "title" in values[0]
    assert "A Light in the Attic" in values[1]
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref is not None
    assert sheet.cell(row=1, column=1).font.bold is True
    assert sheet.column_dimensions["A"].width >= 14


def test_export_service_handles_empty_items(tmp_path: Path) -> None:
    service = ExportService(tmp_path)
    execution_id = uuid4()

    files = service.export_items(
        execution_id=execution_id,
        items=[],
        formats=[OutputFormat.JSON, OutputFormat.CSV, OutputFormat.XLSX],
    )
    assert len(files) == 3

    csv_path = service.get_export_path(execution_id, OutputFormat.CSV)
    assert csv_path is not None
    with csv_path.open("r", encoding="utf-8", newline="") as file_obj:
        rows = list(csv.DictReader(file_obj))
    assert rows == []


def test_get_export_path_returns_none_for_missing_file(tmp_path: Path) -> None:
    service = ExportService(tmp_path)
    assert service.get_export_path(uuid4(), OutputFormat.XLSX) is None
