"""Unit tests for report download heading visibility."""

from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.routers.reports import HEADER_TEXT, _pdf_bytes, _xlsx_bytes

HEADERS = ["Asset ID", "Asset Type", "Brand"]
ROWS = [["AST-00001", "Laptop", "Dell"]]


@pytest.mark.unit
def test_xlsx_column_headings_are_visible():
    wb = load_workbook(BytesIO(_xlsx_bytes("Complete Asset Report", HEADERS, ROWS)))
    ws = wb.active
    heading_row = [cell.value for cell in ws[1]]
    assert heading_row == HEADERS
    assert ws.row_dimensions[1].height == 22
    for cell in ws[1]:
        rgb = (cell.font.color.rgb or "").upper()
        assert rgb.endswith(HEADER_TEXT)
        assert cell.font.bold is True
        assert cell.fill.fgColor.rgb.upper().endswith("7BAAC9")


@pytest.mark.unit
def test_pdf_export_builds_file():
    pdf = _pdf_bytes("Complete Asset Report", HEADERS, ROWS)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 500
