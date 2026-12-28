"""Unit tests for security hardening: production API_KEY, subresource SSRF, formula injection."""

import csv
import json
import secrets
from pathlib import Path
from uuid import uuid4

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import InvalidURLError, UnsafeDestinationError
from app.core.security import validate_url
from app.schemas.automation import OutputFormat
from app.schemas.extraction import ExtractedItem
from app.services.export_service import ExportService, sanitize_spreadsheet_value


def test_production_env_requires_non_empty_api_key() -> None:
    with pytest.raises(ValidationError, match="API_KEY"):
        Settings(app_env="production", api_key="   ")

    dummy_key = secrets.token_urlsafe(16)
    prod_ok = Settings(app_env="production", api_key=dummy_key)
    assert prod_ok.api_key == dummy_key

    dev_ok = Settings(app_env="development", api_key="")
    assert dev_ok.api_key == ""


def test_validate_url_subresource_mode_blocks_ssrf_and_bad_schemes() -> None:
    def public_resolver(_: str) -> list[str]:
        return ["93.184.216.34"]

    def internal_resolver(_: str) -> list[str]:
        return ["10.0.0.42"]

    # Public third-party CDN asset is allowed when require_allowlist=False
    cdn_url = "https://cdn.jsdelivr.net/npm/bootstrap.css"
    assert (
        validate_url(
            cdn_url,
            ["books.toscrape.com"],
            resolver=public_resolver,
            require_allowlist=False,
        )
        == cdn_url
    )

    # Disallowed schemes are still blocked for sub-resources
    with pytest.raises(InvalidURLError):
        validate_url(
            "file:///etc/passwd",
            ["books.toscrape.com"],
            resolver=public_resolver,
            require_allowlist=False,
        )

    # Internal literals and DNS rebinding to private IPs are blocked for sub-resources
    for target in (
        "http://127.0.0.1:6379/",
        "http://localhost:5432/",
        "http://169.254.169.254/latest/meta-data/",
    ):
        with pytest.raises(UnsafeDestinationError):
            validate_url(
                target,
                ["books.toscrape.com"],
                resolver=public_resolver,
                require_allowlist=False,
            )

    with pytest.raises(UnsafeDestinationError):
        validate_url(
            "https://rebind.attacker.example/pixel.png",
            ["books.toscrape.com"],
            resolver=internal_resolver,
            require_allowlist=False,
        )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=CMD|' /C calc'!A0", "'=CMD|' /C calc'!A0"),
        ("+SUM(A1:A2)", "'+SUM(A1:A2)"),
        ("-2+3", "'-2+3"),
        ("@IMPORTXML(A1,A2)", "'@IMPORTXML(A1,A2)"),
        ("\t=1+1", "'\t=1+1"),
        ("\r=1+1", "'\r=1+1"),
        ("  =1+1", "'  =1+1"),
        ("Normal Book Title", "Normal Book Title"),
        (-5, -5),
        (19.99, 19.99),
        (None, None),
    ],
)
def test_sanitize_spreadsheet_value(raw: object, expected: object) -> None:
    assert sanitize_spreadsheet_value(raw) == expected


def test_csv_and_xlsx_neutralize_formula_injection_while_json_stays_raw(tmp_path: Path) -> None:
    exporter = ExportService(tmp_path)
    execution_id = uuid4()
    payload_str = '=HYPERLINK("http://evil.example", "Click")'
    items = [
        ExtractedItem(
            data={"title": payload_str, "delta": -5},
            evidence={},
            source_url="https://books.toscrape.com/",
            source_title="@MaliciousTitle",
        )
    ]

    exporter.export_items(
        execution_id=execution_id,
        items=items,
        formats=[OutputFormat.JSON, OutputFormat.CSV, OutputFormat.XLSX],
    )

    # JSON preserves exact data
    json_path = exporter.get_export_path(execution_id, OutputFormat.JSON)
    assert json_path is not None
    parsed_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed_json["items"][0]["data"]["title"] == payload_str

    # CSV neutralizes formula strings
    csv_path = exporter.get_export_path(execution_id, OutputFormat.CSV)
    assert csv_path is not None
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["title"] == f"'{payload_str}"
    assert rows[0]["source_title"] == "'@MaliciousTitle"
    assert rows[0]["delta"] == "-5"

    # XLSX stores neutralized string with explicit string data_type ('s', never 'f')
    xlsx_path = exporter.get_export_path(execution_id, OutputFormat.XLSX)
    assert xlsx_path is not None
    wb = load_workbook(xlsx_path, data_only=False)
    ws = wb.active
    assert ws is not None
    title_cell = ws.cell(row=2, column=1)
    delta_cell = ws.cell(row=2, column=2)
    assert title_cell.value == f"'{payload_str}"
    assert title_cell.data_type == "s"
    assert delta_cell.value == -5
