"""API integration tests focused on returns endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.asset import Asset


@pytest.mark.integration
def test_return_requires_active_assignment(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    response = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "return_date": "2025-06-01"},
    )
    assert response.status_code == 400
    assert "No active assignment" in response.json()["detail"]


@pytest.mark.integration
def test_list_returns_after_return(
    client: TestClient, auth_headers: dict, assigned_asset: Asset
):
    created = client.post(
        "/api/returns",
        headers=auth_headers,
        json={
            "asset_id": assigned_asset.id,
            "return_date": "2025-06-10",
            "condition": "Fair",
            "accessories": {"bag": True, "mouse": False},
            "remarks": "Scratches on lid",
        },
    )
    assert created.status_code == 201, created.text

    listed = client.get("/api/returns", headers=auth_headers)
    assert listed.status_code == 200
    match = next(r for r in listed.json() if r["asset_id"] == assigned_asset.id)
    assert match["condition"] == "Fair"
    assert match["accessories"]["bag"] is True
    assert match["remarks"] == "Scratches on lid"


@pytest.mark.integration
def test_returns_require_authentication(client: TestClient, assigned_asset: Asset):
    response = client.post(
        "/api/returns",
        json={"asset_id": assigned_asset.id, "return_date": "2025-06-01"},
    )
    assert response.status_code == 401
