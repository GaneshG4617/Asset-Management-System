"""Asset health API: calculated status, completed repairs, and access control."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetRepair
from tests.fixtures.users import _login_headers


def _money(value) -> Decimal:
    return Decimal(str(value))


def _health(client: TestClient, headers: dict, asset_id: int) -> dict:
    response = client.get(f"/api/assets/{asset_id}/health", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _completed(asset_id: int, when: date, problem: str, cost: str | None) -> AssetRepair:
    return AssetRepair(
        asset_id=asset_id,
        repair_date=when,
        problem=problem,
        repair_cost=None if cost is None else Decimal(cost),
        status="Completed",
        returned_date=when,
    )


@pytest.mark.integration
def test_health_endpoint_healthy_asset(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today + timedelta(days=400)
    db.add(
        _completed(available_asset.id, date(2025, 3, 1), "Battery", "2000.00"),
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["asset_id"] == available_asset.id
    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["indicators"] == []
    assert data["repair_count"] == 1
    assert _money(data["repair_cost"]) == Decimal("2000.00")
    assert _money(data["purchase_cost"]) == Decimal("80000.00")
    assert data["warranty_status"] == "ACTIVE"
    assert data["summary"] == "No significant health issues detected."


@pytest.mark.integration
def test_health_endpoint_attention_from_repair_count(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today + timedelta(days=400)
    db.add_all(
        [
            _completed(available_asset.id, date(2025, 3, 1), "Battery", "3000.00"),
            _completed(available_asset.id, date(2025, 5, 1), "Keyboard", "3000.00"),
            _completed(available_asset.id, date(2025, 7, 1), "Trackpad", "4000.00"),
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "ATTENTION"
    assert data["reasons"] == ["3 completed repairs recorded"]
    assert data["repair_count"] == 3
    assert _money(data["repair_cost"]) == Decimal("10000.00")
    assert data["warranty_status"] == "ACTIVE"


@pytest.mark.integration
def test_health_endpoint_critical_asset(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today - timedelta(days=10)
    db.add_all(
        [
            _completed(available_asset.id, date(2024, 1, 1), f"Repair {index}", "9000.00")
            for index in range(1, 6)
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "CRITICAL"
    assert data["warranty_status"] == "EXPIRED"
    assert data["repair_count"] == 5
    assert _money(data["repair_cost"]) == Decimal("45000.00")
    assert "Warranty has expired" not in data["reasons"]
    assert "5 completed repairs recorded" in data["reasons"]
    assert "Repair cost is 56.3% of purchase cost" in data["reasons"]


@pytest.mark.integration
def test_health_warranty_expiring_within_30_days(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = date.today() + timedelta(days=20)
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["warranty_status"] == "EXPIRING_SOON"
    assert data["warranty_note"] == "Expires in 20 days"
    assert data["warranty_days_remaining"] == 20
    assert data["repair_count"] == 0
    assert _money(data["repair_cost"]) == Decimal("0.00")


@pytest.mark.integration
def test_health_ignores_cancelled_and_in_progress_repairs(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = today + timedelta(days=400)
    db.add_all(
        [
            _completed(available_asset.id, date(2025, 2, 1), "Battery", "2000.00"),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 4, 1),
                problem="Still open",
                repair_cost=Decimal("50000.00"),
                status="In Progress",
            ),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 5, 1),
                problem="Dropped",
                repair_cost=Decimal("90000.00"),
                status="Cancelled",
                returned_date=date(2025, 5, 2),
            ),
        ]
    )
    db.commit()

    data = _health(client, auth_headers, available_asset.id)
    detail = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers)

    assert data["status"] == "HEALTHY"
    assert data["repair_count"] == 1
    assert _money(data["repair_cost"]) == Decimal("2000.00")
    assert data["reasons"] == []
    assert detail.status_code == 200
    assert detail.json()["repair_summary"]["count"] == 3
    assert _money(detail.json()["repair_summary"]["total_cost"]) == Decimal("142000.00")


@pytest.mark.integration
def test_health_missing_purchase_cost_and_warranty(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = None
    available_asset.purchase_date = None
    available_asset.warranty_months = None
    available_asset.warranty_expiry_date = None
    db.add(_completed(available_asset.id, date(2025, 4, 1), "Board", "10000.00"))
    db.commit()

    data = _health(client, auth_headers, available_asset.id)
    detail = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers)

    assert data["status"] == "HEALTHY"
    assert data["reasons"] == []
    assert data["purchase_cost"] is None
    assert data["warranty_status"] == "NONE"
    assert data["repair_count"] == 1
    assert _money(data["repair_cost"]) == Decimal("10000.00")
    assert detail.status_code == 200
    assert detail.json()["purchase_cost"] is None
    assert detail.json()["warranty_status"] == "NONE"
    assert any(event["action"] == "ADDED_TO_INVENTORY" for event in detail.json()["history"])


@pytest.mark.integration
def test_health_with_no_repairs(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.purchase_cost = Decimal("80000.00")
    available_asset.warranty_expiry_date = date.today() + timedelta(days=200)
    db.commit()

    data = _health(client, auth_headers, available_asset.id)

    assert data["status"] == "HEALTHY"
    assert data["repair_count"] == 0
    assert _money(data["repair_cost"]) == Decimal("0.00")
    assert data["reasons"] == []


@pytest.mark.integration
def test_health_uses_condition_and_open_repair(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.condition = "Damaged"
    available_asset.status = "AVAILABLE"
    available_asset.warranty_expiry_date = date.today() - timedelta(days=5)
    db.commit()

    damaged = _health(client, auth_headers, available_asset.id)
    assert damaged["status"] == "ATTENTION"
    assert damaged["reasons"] == ["Asset condition is Damaged"]
    assert damaged["warranty_status"] == "EXPIRED"

    available_asset.condition = "Fair"
    available_asset.status = "UNDER_REPAIR"
    db.commit()
    repairing = _health(client, auth_headers, available_asset.id)
    assert repairing["status"] == "ATTENTION"
    assert repairing["reasons"] == ["Asset is currently under repair"]

    available_asset.condition = "Beyond Repair"
    available_asset.status = "AVAILABLE"
    db.commit()
    beyond = _health(client, auth_headers, available_asset.id)
    assert beyond["status"] == "CRITICAL"
    assert beyond["reasons"] == ["Asset is marked Beyond Repair"]


@pytest.mark.integration
def test_health_unknown_asset_is_not_found(client: TestClient, auth_headers: dict):
    response = client.get("/api/assets/99999/health", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.integration
def test_health_requires_authentication(client: TestClient, available_asset: Asset):
    response = client.get(f"/api/assets/{available_asset.id}/health")
    assert response.status_code == 401


@pytest.mark.integration
def test_health_requires_assets_read_permission(
    client: TestClient, user_with_permissions, available_asset: Asset
):
    user = user_with_permissions(permissions={"employees": "read"})
    headers = _login_headers(client, user.email, "UserPass123!")
    response = client.get(f"/api/assets/{available_asset.id}/health", headers=headers)
    assert response.status_code == 403


@pytest.mark.integration
def test_health_allows_assets_read_permission(
    client: TestClient, user_with_permissions, available_asset: Asset
):
    user = user_with_permissions(permissions={"assets": "read"})
    headers = _login_headers(client, user.email, "UserPass123!")
    data = _health(client, headers, available_asset.id)
    assert data["asset_id"] == available_asset.id
    assert data["status"] == "HEALTHY"
