"""Controlled export service for JSON, CSV, and XLSX files."""

import csv
import json
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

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
        meta_columns = [
            "source_url",
            "source_title",
            "extracted_at",
            "validation_status",
        ]
        headers = [*data_columns, *meta_columns]
        rows = self._build_rows(items, data_columns)

        workbook = Workbook()
        sheet = workbook.active
        assert sheet is not None
        sheet.title = "Extracted Data"
        sheet.views.sheetView[0].showGridLines = False

        # Palette & reusable styles
        data_header_fill = PatternFill(fill_type="solid", start_color="1E293B", end_color="1E293B")
        meta_header_fill = PatternFill(fill_type="solid", start_color="334155", end_color="334155")
        zebra_fill = PatternFill(fill_type="solid", start_color="F8FAFC", end_color="F8FAFC")
        white_fill = PatternFill(fill_type="solid", start_color="FFFFFF", end_color="FFFFFF")
        valid_fill = PatternFill(fill_type="solid", start_color="DCFCE7", end_color="DCFCE7")

        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        body_font = Font(name="Calibri", size=10, color="0F172A")
        meta_font = Font(name="Calibri", size=9, color="475569")
        valid_font = Font(name="Calibri", size=10, bold=True, color="166534")

        thin_gray = Side(style="thin", color="CBD5E1")
        medium_accent = Side(style="medium", color="6366F1")
        divider_side = Side(style="medium", color="64748B")

        # Write styled header row
        safe_headers = [str(sanitize_spreadsheet_value(header)) for header in headers]
        sheet.append(safe_headers)
        sheet.row_dimensions[1].height = 28
        first_meta_col = len(data_columns) + 1

        for col_idx, cell in enumerate(sheet[1], start=1):
            is_meta = col_idx >= first_meta_col
            cell.data_type = "s"
            cell.font = header_font
            cell.fill = meta_header_fill if is_meta else data_header_fill
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            cell.border = Border(
                top=thin_gray,
                bottom=medium_accent,
                left=divider_side if (is_meta and col_idx == first_meta_col) else thin_gray,
                right=thin_gray,
            )

        # Write styled data rows with clear borders, zebra striping, and metadata divider
        for row_idx, row in enumerate(rows, start=2):
            sheet.append([row.get(col) for col in headers])
            sheet.row_dimensions[row_idx].height = 22
            row_fill = zebra_fill if row_idx % 2 == 1 else white_fill

            for col_idx, cell in enumerate(sheet[row_idx], start=1):
                col_name = headers[col_idx - 1]
                is_meta = col_idx >= first_meta_col
                is_numeric = isinstance(cell.value, (int, float)) and not isinstance(
                    cell.value, bool
                )

                if isinstance(cell.value, str):
                    cell.data_type = "s"

                cell.border = Border(
                    top=thin_gray,
                    bottom=thin_gray,
                    left=divider_side if (is_meta and col_idx == first_meta_col) else thin_gray,
                    right=thin_gray,
                )

                if col_name == "validation_status" and cell.value == "valid":
                    cell.fill = valid_fill
                    cell.font = valid_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.fill = row_fill
                    cell.font = meta_font if is_meta else body_font
                    cell.alignment = Alignment(
                        horizontal="right" if is_numeric else "left",
                        vertical="center",
                        wrap_text=True,
                    )

        # Auto-fit column widths with generous padding for readability
        for col_idx, header in enumerate(headers, start=1):
            max_len = len(header)
            for row in rows:
                value = row.get(header)
                if value is not None:
                    max_len = max(max_len, len(str(value)))
            width = min(max(max_len + 4, 14), 48)
            sheet.column_dimensions[get_column_letter(col_idx)].width = width

        # Freeze header row, enable auto-filter, and configure landscape print layout
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0

        workbook.save(path)
