"""Asset detail snapshot fields: current assignment, warranty days, repair totals."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetRepair
from app.models.employee import Employee


def _detail(client: TestClient, auth_headers: dict, asset_id: int) -> dict:
    response = client.get(f"/api/assets/{asset_id}", headers=auth_headers)
    assert response.status_code == 200, response.text
    return response.json()


def _money(value) -> Decimal:
    return Decimal(str(value))


@pytest.mark.integration
def test_detail_still_returns_history_specs_and_attachments(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    data = _detail(client, auth_headers, available_asset.id)
    assert data["asset_code"] == available_asset.asset_code
    assert data["status"] == "AVAILABLE"
    assert data["brand"] == "Dell"
    assert data["model"] == "Latitude 5440"
    assert data["specifications"]["processor"] == "Intel Core i5"
    assert data["attachments"] == []
    assert any(event["action"] == "ADDED_TO_INVENTORY" for event in data["history"])
    assert data["current_assignment"] is None
    assert data["repair_summary"]["count"] == 0
    assert _money(data["repair_summary"]["total_cost"]) == Decimal("0.00")
    assert data["warranty_status"] == "NONE"
    assert data["warranty_days_remaining"] is None


@pytest.mark.integration
def test_snapshot_missing_optional_fields_do_not_error(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    available_asset.location = None
    available_asset.purchase_date = None
    available_asset.purchase_cost = None
    available_asset.warranty_months = None
    available_asset.warranty_expiry_date = None
    db.commit()

    data = _detail(client, auth_headers, available_asset.id)
    assert data["location"] is None
    assert data["purchase_date"] is None
    assert data["purchase_cost"] is None
    assert data["warranty_expiry_date"] is None
    assert data["warranty_status"] == "NONE"
    assert data["warranty_days_remaining"] is None
    assert data["current_assignment"] is None
    assert data["repair_summary"]["count"] == 0
    assert len(data["history"]) >= 1


@pytest.mark.integration
def test_snapshot_current_employee_assignment(
    client: TestClient, auth_headers: dict, assigned_asset: Asset, employee_a: Employee
):
    data = _detail(client, auth_headers, assigned_asset.id)
    assert data["status"] == "ASSIGNED"
    current = data["current_assignment"]
    assert current["assignment_kind"] == "employee"
    assert current["employee_name"] == employee_a.name
    assert current["employee_id"] == employee_a.id
    assert data["location"] == "Mumbai Office"
    assert data["condition"] == "Refurbished"


@pytest.mark.integration
def test_snapshot_current_team_assignment(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    employee_a: Employee,
    employee_c: Employee,
):
    created = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "kind": "team",
            "team_department": "Engineering",
            "member_ids": [employee_a.id, employee_c.id],
            "assigned_date": "2025-05-10",
        },
    )
    assert created.status_code == 201, created.text

    data = _detail(client, auth_headers, available_asset.id)
    current = data["current_assignment"]
    assert current["assignment_kind"] == "team"
    assert current["team_department"] == "Engineering"
    assert current["employee_name"] == "Team: Engineering"
    assert data["status"] == "ASSIGNED"


@pytest.mark.integration
def test_snapshot_repair_count_and_cost(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    db.add_all(
        [
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 3, 1),
                problem="Battery",
                repair_cost=Decimal("5000.00"),
                status="Completed",
            ),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 6, 1),
                problem="Keyboard",
                repair_cost=Decimal("3500.00"),
                status="Completed",
            ),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 8, 1),
                problem="Screen",
                repair_cost=Decimal("10000.00"),
                status="Completed",
            ),
        ]
    )
    db.commit()

    data = _detail(client, auth_headers, available_asset.id)
    assert data["repair_summary"]["count"] == 3
    assert _money(data["repair_summary"]["total_cost"]) == Decimal("18500.00")
    assert any(event["action"] == "ADDED_TO_INVENTORY" for event in data["history"])


@pytest.mark.integration
def test_snapshot_sums_known_repair_costs_only(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    db.add_all(
        [
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 4, 1),
                problem="Known",
                repair_cost=Decimal("2000.00"),
                status="Completed",
            ),
            AssetRepair(
                asset_id=available_asset.id,
                repair_date=date(2025, 5, 1),
                problem="Unknown",
                repair_cost=None,
                status="In Progress",
            ),
        ]
    )
    db.commit()

    data = _detail(client, auth_headers, available_asset.id)
    assert data["status"] == "AVAILABLE"
    assert data["repair_summary"]["count"] == 2
    assert _money(data["repair_summary"]["total_cost"]) == Decimal("2000.00")


@pytest.mark.integration
def test_snapshot_repairs_without_cost_do_not_fake_zero(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    db.add(
        AssetRepair(
            asset_id=available_asset.id,
            repair_date=date(2025, 4, 1),
            problem="Unknown cost",
            repair_cost=None,
            status="Completed",
        )
    )
    db.commit()

    data = _detail(client, auth_headers, available_asset.id)
    assert data["repair_summary"]["count"] == 1
    assert data["repair_summary"]["total_cost"] is None


@pytest.mark.integration
def test_snapshot_warranty_days_remaining(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    today = date.today()
    available_asset.purchase_date = date(2025, 4, 10)
    available_asset.warranty_months = 36
    available_asset.warranty_expiry_date = today + timedelta(days=560)
    db.commit()

    active = _detail(client, auth_headers, available_asset.id)
    assert active["warranty_status"] == "ACTIVE"
    assert active["warranty_days_remaining"] == 560

    available_asset.warranty_expiry_date = today + timedelta(days=10)
    db.commit()
    soon = _detail(client, auth_headers, available_asset.id)
    assert soon["warranty_status"] == "EXPIRING_SOON"
    assert soon["warranty_days_remaining"] == 10

    available_asset.warranty_expiry_date = today - timedelta(days=3)
    db.commit()
    expired = _detail(client, auth_headers, available_asset.id)
    assert expired["warranty_status"] == "EXPIRED"
    assert expired["warranty_days_remaining"] == -3

    available_asset.warranty_expiry_date = today
    db.commit()
    due = _detail(client, auth_headers, available_asset.id)
    assert due["warranty_status"] == "EXPIRING_SOON"
    assert due["warranty_days_remaining"] == 0


@pytest.mark.integration
def test_snapshot_under_repair_and_dumped_assets(
    client: TestClient,
    auth_headers: dict,
    under_repair_asset: Asset,
    dumped_asset: Asset,
):
    repairing = _detail(client, auth_headers, under_repair_asset.id)
    assert repairing["status"] == "UNDER_REPAIR"
    assert repairing["current_assignment"] is None
    assert repairing["repair_summary"]["count"] == 0
    assert any(event["action"] == "SENT_FOR_REPAIR" for event in repairing["history"])

    dumped = _detail(client, auth_headers, dumped_asset.id)
    assert dumped["status"] == "DUMPED"
    assert dumped["current_assignment"] is None
    assert any(event["action"] == "DUMPED" for event in dumped["history"])
    assert dumped["repair_summary"]["count"] == 0


@pytest.mark.integration
def test_asset_detail_still_requires_authentication(client: TestClient, available_asset: Asset):
    response = client.get(f"/api/assets/{available_asset.id}")
    assert response.status_code == 401


@pytest.mark.integration
def test_detail_includes_dump_date_and_reason(
    client: TestClient, auth_headers: dict, available_asset: Asset
):
    before = _detail(client, auth_headers, available_asset.id)
    assert before["dumped_at"] is None
    assert before["dump_reason"] is None

    response = client.post(
        "/api/dump",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "dump_date": "2026-01-15",
            "reason": "Motherboard failed",
        },
    )
    assert response.status_code in (200, 201), response.text

    data = _detail(client, auth_headers, available_asset.id)
    assert data["status"] == "DUMPED"
    assert data["dumped_at"] == "2026-01-15"
    assert data["dump_reason"] == "Motherboard failed"
