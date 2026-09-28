"""API integration tests for vendors."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.vendor import Vendor
from app.services.history import append_history


@pytest.mark.integration
def test_create_and_list_vendor(client: TestClient, auth_headers: dict):
    created = client.post(
        "/api/vendors",
        headers=auth_headers,
        json={
            "vendor_code": "VEN-100",
            "name": "Tech Supplies Ltd",
            "contact_person": "Riya",
            "email": "riya@techsupplies.com",
            "phone": "9111111111",
            "status": "Active",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["vendor_code"] == "VEN-100"

    listed = client.get("/api/vendors", headers=auth_headers)
    assert listed.status_code == 200
    assert any(v["name"] == "Tech Supplies Ltd" for v in listed.json())


@pytest.mark.integration
def test_duplicate_vendor_code_rejected(
    client: TestClient, auth_headers: dict, vendor_a: Vendor
):
    response = client.post(
        "/api/vendors",
        headers=auth_headers,
        json={"vendor_code": vendor_a.vendor_code, "name": "Clone Vendor"},
    )
    assert response.status_code == 400
    assert "Vendor code already exists" in response.json()["detail"]


@pytest.mark.integration
def test_get_and_update_vendor(
    client: TestClient, auth_headers: dict, vendor_a: Vendor
):
    detail = client.get(f"/api/vendors/{vendor_a.id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["name"] == "Vendor A"

    updated = client.put(
        f"/api/vendors/{vendor_a.id}",
        headers=auth_headers,
        json={"phone": "9222222222", "status": "Active"},
    )
    assert updated.status_code == 200
    assert updated.json()["phone"] == "9222222222"


@pytest.mark.integration
def test_get_nonexistent_vendor(client: TestClient, auth_headers: dict):
    assert client.get("/api/vendors/99999", headers=auth_headers).status_code == 404


@pytest.mark.integration
def test_delete_vendor(client: TestClient, auth_headers: dict, inactive_vendor: Vendor):
    response = client.delete(f"/api/vendors/{inactive_vendor.id}", headers=auth_headers)
    assert response.status_code == 204
    listed = client.get("/api/vendors", headers=auth_headers)
    assert all(v["id"] != inactive_vendor.id for v in listed.json())


@pytest.mark.integration
def test_delete_vendor_blocked_when_active(
    client: TestClient, auth_headers: dict, vendor_a: Vendor
):
    response = client.delete(f"/api/vendors/{vendor_a.id}", headers=auth_headers)
    assert response.status_code == 400
    assert "Inactive" in response.json()["detail"]


@pytest.mark.integration
def test_delete_vendor_blocked_when_supplied_assets(
    client: TestClient, auth_headers: dict, db: Session, vendor_a: Vendor, available_asset
):
    vendor_a.status = "Inactive"
    db.commit()
    response = client.delete(f"/api/vendors/{vendor_a.id}", headers=auth_headers)
    assert response.status_code == 400
    assert "purchase history" in response.json()["detail"]


@pytest.mark.integration
def test_vendor_detail_includes_purchased_assets_and_history(
    client: TestClient,
    auth_headers: dict,
    db: Session,
    vendor_a: Vendor,
    laptop_asset,
    monitor_asset,
):
    append_history(
        db,
        asset_id=laptop_asset.id,
        action="PURCHASED",
        description=f"Purchased from {vendor_a.name}",
        performed_by="Admin User",
    )
    append_history(
        db,
        asset_id=laptop_asset.id,
        action="RECEIVED",
        description="Received into inventory",
        performed_by="Admin User",
    )
    db.commit()

    listed = client.get("/api/vendors", headers=auth_headers)
    match = next(v for v in listed.json() if v["id"] == vendor_a.id)
    assert match["has_supplied_assets"] is True

    detail = client.get(f"/api/vendors/{vendor_a.id}", headers=auth_headers)
    assert detail.status_code == 200, detail.text
    data = detail.json()
    codes = {a["asset_code"] for a in data["assets"]}
    assert laptop_asset.asset_code in codes
    assert monitor_asset.asset_code in codes
    assert all(a["asset_type_name"] for a in data["assets"])
    actions = {h["action"] for h in data["history"]}
    assert "PURCHASED" in actions
    assert "RECEIVED" in actions
    assert all(h["asset_code"] for h in data["history"])


@pytest.mark.integration
def test_vendors_require_auth(client: TestClient):
    assert client.get("/api/vendors").status_code == 401
