"""API integration tests for vendors."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.vendor import Vendor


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
def test_delete_vendor(client: TestClient, auth_headers: dict, vendor_a: Vendor):
    response = client.delete(f"/api/vendors/{vendor_a.id}", headers=auth_headers)
    assert response.status_code == 204
    listed = client.get("/api/vendors", headers=auth_headers)
    assert all(v["id"] != vendor_a.id for v in listed.json())


@pytest.mark.integration
def test_vendors_require_auth(client: TestClient):
    assert client.get("/api/vendors").status_code == 401
