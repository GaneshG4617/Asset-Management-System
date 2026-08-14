"""API integration tests focused on repairs endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.asset import Asset


@pytest.mark.integration
def test_cannot_complete_already_completed_repair_via_api(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    start = client.post(
        "/api/repairs",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "repair_date": "2025-07-01",
            "problem": "Speaker crackle",
        },
    )
    assert start.status_code == 201
    repair_id = start.json()["id"]

    first = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-08", "status": "Completed"},
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-09", "status": "Completed"},
    )
    assert second.status_code == 400
    assert "already completed" in second.json()["detail"].lower()


@pytest.mark.integration
def test_list_repairs_includes_created_record(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    created = client.post(
        "/api/repairs",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "repair_date": "2025-07-01",
            "problem": "Trackpad dead",
            "repair_vendor": "PadFix",
        },
    )
    assert created.status_code == 201

    listed = client.get("/api/repairs", headers=auth_headers)
    assert listed.status_code == 200
    assert any(r["asset_id"] == available_asset.id for r in listed.json())


@pytest.mark.integration
def test_repairs_require_authentication(client: TestClient, available_asset: Asset):
    response = client.post(
        "/api/repairs",
        json={
            "asset_id": available_asset.id,
            "repair_date": "2025-07-01",
            "problem": "x",
        },
    )
    assert response.status_code == 401
