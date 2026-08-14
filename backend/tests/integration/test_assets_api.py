"""API integration tests for asset CRUD."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.asset import Asset, AssetType
from app.models.vendor import Vendor


@pytest.mark.integration
def test_create_valid_asset_successfully(
    client: TestClient,
    auth_headers: dict,
    asset_type_laptop: AssetType,
    vendor_a: Vendor,
):
    response = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": asset_type_laptop.id,
            "vendor_id": vendor_a.id,
            "brand": "Dell",
            "model": "Latitude 5550",
            "serial_number": "SN-CREATE-001",
            "purchase_date": "2025-01-10",
            "purchase_cost": "65000.00",
            "received_date": "2025-01-12",
            "location": "Mumbai",
            "condition": "New",
            "specifications": {
                "processor": "Intel i7",
                "ram": "32 GB",
                "storage": "1 TB",
            },
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["asset_code"] == "AST-CPU-00001"
    assert data["status"] == "AVAILABLE"
    assert data["serial_number"] == "SN-CREATE-001"
    assert data["specifications"]["processor"] == "Intel i7"
    assert data["specifications"]["ram"] == "32 GB"
    actions = [h["action"] for h in data["history"]]
    assert "PURCHASED" in actions
    assert "RECEIVED" in actions
    assert "ADDED_TO_INVENTORY" in actions


@pytest.mark.integration
def test_duplicate_serial_number_is_rejected(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    asset_type_laptop: AssetType,
):
    response = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": asset_type_laptop.id,
            "brand": "HP",
            "model": "X360",
            "serial_number": available_asset.serial_number,
        },
    )
    assert response.status_code == 400
    assert "Serial number already exists" in response.json()["detail"]


@pytest.mark.integration
def test_required_fields_are_validated(client: TestClient, auth_headers: dict):
    response = client.post(
        "/api/assets",
        headers=auth_headers,
        json={"brand": "Dell"},
    )
    assert response.status_code == 422


@pytest.mark.integration
def test_invalid_vendor_is_rejected(
    client: TestClient, auth_headers: dict, asset_type_laptop: AssetType
):
    response = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": asset_type_laptop.id,
            "vendor_id": 99999,
            "brand": "Dell",
            "model": "X",
            "serial_number": "SN-BAD-VENDOR",
        },
    )
    assert response.status_code == 400
    assert "Invalid vendor" in response.json()["detail"]


@pytest.mark.integration
def test_invalid_asset_type_is_rejected(client: TestClient, auth_headers: dict):
    response = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": 99999,
            "brand": "Dell",
            "model": "X",
            "serial_number": "SN-BAD-TYPE",
        },
    )
    assert response.status_code == 400
    assert "Invalid asset type" in response.json()["detail"]


@pytest.mark.integration
def test_list_and_get_asset(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    listed = client.get("/api/assets", headers=auth_headers)
    assert listed.status_code == 200
    assert any(a["id"] == available_asset.id for a in listed.json())

    detail = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["asset_code"] == available_asset.asset_code


@pytest.mark.integration
def test_update_asset_stores_changes(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    response = client.put(
        f"/api/assets/{available_asset.id}",
        headers=auth_headers,
        json={"brand": "Lenovo", "location": "Pune Office", "condition": "Fair"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["brand"] == "Lenovo"
    assert data["location"] == "Pune Office"
    assert data["condition"] == "Fair"


@pytest.mark.integration
def test_dumped_asset_cannot_be_edited(
    client: TestClient, auth_headers: dict, dumped_asset: Asset
):
    response = client.put(
        f"/api/assets/{dumped_asset.id}",
        headers=auth_headers,
        json={"brand": "ShouldFail"},
    )
    assert response.status_code == 400
    assert "Cannot edit a dumped asset" in response.json()["detail"]


@pytest.mark.integration
def test_get_nonexistent_asset_returns_404(client: TestClient, auth_headers: dict):
    response = client.get("/api/assets/99999", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.integration
def test_assets_require_authentication(client: TestClient, asset_type_laptop: AssetType):
    response = client.get("/api/assets")
    assert response.status_code == 401

    response = client.post(
        "/api/assets",
        json={
            "asset_type_id": asset_type_laptop.id,
            "brand": "Dell",
            "model": "X",
            "serial_number": "SN-NO-AUTH",
        },
    )
    assert response.status_code == 401
