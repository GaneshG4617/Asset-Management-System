"""API integration tests for report period filters and downloads."""

from __future__ import annotations

from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.models.asset import Asset, AssetType
from app.models.vendor import Vendor


@pytest.mark.integration
def test_complete_assets_period_filters_and_download(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    asset_type_laptop: AssetType,
    vendor_a: Vendor,
):
    today = date.today().isoformat()
    created = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": asset_type_laptop.id,
            "vendor_id": vendor_a.id,
            "brand": "Lenovo",
            "model": "ThinkPad",
            "serial_number": "SN-REPORT-TODAY",
            "purchase_date": today,
            "purchase_cost": "40000.00",
            "condition": "New",
        },
    )
    assert created.status_code == 201, created.text

    all_rows = client.get("/api/reports/complete-assets?period=all", headers=auth_headers)
    assert all_rows.status_code == 200, all_rows.text
    all_codes = {row["asset_code"] for row in all_rows.json()}
    assert available_asset.asset_code in all_codes
    assert created.json()["asset_code"] in all_codes

    daily = client.get("/api/reports/complete-assets?period=daily", headers=auth_headers)
    assert daily.status_code == 200, daily.text
    daily_codes = {row["asset_code"] for row in daily.json()}
    assert created.json()["asset_code"] in daily_codes
    assert available_asset.asset_code not in daily_codes

    download = client.get(
        "/api/reports/complete-assets?period=daily&format=xlsx",
        headers=auth_headers,
    )
    assert download.status_code == 200, download.text
    assert "spreadsheet" in download.headers["content-type"]
    assert 'filename="complete_assets_daily.xlsx"' in download.headers["content-disposition"]
    workbook = load_workbook(BytesIO(download.content))
    heading_row = [cell.value for cell in workbook.active[1]]
    assert heading_row[0] == "Asset ID"
    assert "Status" in heading_row
    assert "Employee" in heading_row
    header_rgb = (workbook.active["A1"].font.color.rgb or "").upper()
    assert header_rgb.endswith("1F3F54")


@pytest.mark.integration
def test_invalid_period_is_rejected(client: TestClient, auth_headers: dict):
    response = client.get("/api/reports/repairs?period=yesterday", headers=auth_headers)
    assert response.status_code == 400
