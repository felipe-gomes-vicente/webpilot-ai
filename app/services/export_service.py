"""Controlled export service for JSON, CSV, and XLSX files."""

import csv
import json
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from openpyxl import Workbook

from app.core.exceptions import ExportError
from app.schemas.automation import OutputFormat
from app.schemas.extraction import ExtractedItem

MEDIA_TYPES: dict[OutputFormat, str] = {
    OutputFormat.JSON: "application/json",
    OutputFormat.CSV: "text/csv; charset=utf-8",
    OutputFormat.XLSX: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_spreadsheet_value(value: object) -> object:
    """Neutralize spreadsheet formula injection (CWE-1236) on untrusted string cells."""
    if isinstance(value, str) and (
        value.startswith(_FORMULA_PREFIXES) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return f"'{value}"
    return value


class ExportService:
    """Exports extracted items to validated files inside a controlled directory."""

    def __init__(self, export_dir: str | Path = "exports") -> None:
        self.export_dir = Path(export_dir).resolve()
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, execution_id: UUID, output_format: OutputFormat) -> Path:
        """Build a safe filename scoped to execution_id and prevent path traversal."""
        filename = f"{execution_id}.{output_format.value}"
        target = (self.export_dir / filename).resolve()
        if self.export_dir not in target.parents:
            raise ExportError("Resolved export path escapes the configured export directory.")
        return target

    @staticmethod
    def _collect_columns(items: Sequence[ExtractedItem]) -> list[str]:
        columns: list[str] = []
        for item in items:
            for key in item.data:
                if key not in columns:
                    columns.append(key)
        return columns

    @staticmethod
    def _build_rows(
        items: Sequence[ExtractedItem],
        columns: Sequence[str],
    ) -> list[dict[str, object]]:
        rows: list[dict[str, object]] = []
        for item in items:
            row: dict[str, object] = {
                col: sanitize_spreadsheet_value(item.data.get(col)) for col in columns
            }
            row["source_url"] = sanitize_spreadsheet_value(item.source_url)
            row["source_title"] = sanitize_spreadsheet_value(item.source_title)
            row["extracted_at"] = item.extracted_at.isoformat()
            row["validation_status"] = sanitize_spreadsheet_value(item.validation_status)
            rows.append(row)
        return rows

    def export_items(
        self,
        *,
        execution_id: UUID,
        items: Sequence[ExtractedItem],
        formats: Sequence[OutputFormat],
    ) -> list[str]:
        """Generate requested export files and return their safe filenames."""
        generated: list[str] = []
        unique_formats: list[OutputFormat] = []
        for fmt in formats:
            if fmt not in unique_formats:
                unique_formats.append(fmt)

        for fmt in unique_formats:
            path = self._resolve_safe_path(execution_id, fmt)
            try:
                if fmt == OutputFormat.JSON:
                    self._write_json(path, execution_id=execution_id, items=items)
                elif fmt == OutputFormat.CSV:
                    self._write_csv(path, items=items)
                elif fmt == OutputFormat.XLSX:
                    self._write_xlsx(path, items=items)
                else:
                    raise ExportError(f"Unsupported export format '{fmt}'.")
            except ExportError:
                raise
            except Exception as exc:
                raise ExportError(f"Failed to export '{fmt.value}' file: {exc}") from exc

            if not path.is_file() or path.stat().st_size == 0:
                raise ExportError(f"Generated export file '{path.name}' is missing or empty.")
            generated.append(path.name)

        return generated

    def get_export_path(self, execution_id: UUID, output_format: OutputFormat) -> Path | None:
        """Return the resolved path for an existing export file, or None if absent."""
        path = self._resolve_safe_path(execution_id, output_format)
        if not path.is_file():
            return None
        return path

    def _write_json(
        self,
        path: Path,
        *,
        execution_id: UUID,
        items: Sequence[ExtractedItem],
    ) -> None:
        payload = {
            "execution_id": str(execution_id),
            "item_count": len(items),
            "items": [item.model_dump(mode="json") for item in items],
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def _write_csv(self, path: Path, *, items: Sequence[ExtractedItem]) -> None:
        data_columns = self._collect_columns(items)
        headers = [
            *data_columns,
            "source_url",
            "source_title",
            "extracted_at",
            "validation_status",
        ]
        rows = self._build_rows(items, data_columns)
        with path.open("w", encoding="utf-8", newline="") as file_obj:
            writer = csv.DictWriter(file_obj, fieldnames=headers)
            writer.writeheader()
            writer.writerows(rows)

    def _write_xlsx(self, path: Path, *, items: Sequence[ExtractedItem]) -> None:
        data_columns = self._collect_columns(items)
        headers = [
            *data_columns,
            "source_url",
            "source_title",
            "extracted_at",
            "validation_status",
        ]
        rows = self._build_rows(items, data_columns)

        workbook = Workbook()
        sheet = workbook.active
        assert sheet is not None
        sheet.title = "Extracted Data"
        safe_headers = [str(sanitize_spreadsheet_value(header)) for header in headers]
        sheet.append(safe_headers)
        for cell in sheet[1]:
            cell.data_type = "s"
        for row_idx, row in enumerate(rows, start=2):
            sheet.append([row.get(col) for col in headers])
            for cell in sheet[row_idx]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        workbook.save(path)
