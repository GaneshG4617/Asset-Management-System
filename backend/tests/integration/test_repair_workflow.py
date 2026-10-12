"""Repair workflow rules: an open repair must be completed or cancelled before anything else."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetHistory, AssetRepair, AssetReturn
from app.models.employee import Employee


def _start_repair(client: TestClient, headers: dict, asset_id: int, repair_date: str = "2025-07-05") -> int:
    response = client.post(
        "/api/repairs",
        headers=headers,
        json={"asset_id": asset_id, "repair_date": repair_date, "problem": "Fan noise"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _assign(client: TestClient, headers: dict, asset_id: int, employee_id: int, when: str = "2025-07-01") -> None:
    response = client.post(
        "/api/assignments",
        headers=headers,
        json={"asset_id": asset_id, "employee_id": employee_id, "assigned_date": when},
    )
    assert response.status_code == 201, response.text


def _actions(db: Session, asset_id: int) -> list[str]:
    db.expire_all()
    rows = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == asset_id, AssetHistory.action != "HEALTH_CHANGED")
        .order_by(AssetHistory.id)
        .all()
    )
    return [row.action for row in rows]


@pytest.mark.integration
def test_dump_is_blocked_while_repair_is_open(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    repair_id = _start_repair(client, auth_headers, available_asset.id)

    dump = client.post(
        "/api/dump",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "dump_date": "2025-07-06", "reason": "Scrap"},
    )
    assert dump.status_code == 400
    assert "Complete or cancel the open repair" in dump.json()["detail"]

    db.refresh(available_asset)
    assert available_asset.status == "UNDER_REPAIR"
    assert available_asset.dumped_at is None

    done = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-08"},
    )
    assert done.status_code == 200, done.text
    dump = client.post(
        "/api/dump",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "dump_date": "2025-07-09", "reason": "Scrap"},
    )
    assert dump.status_code == 200, dump.text


@pytest.mark.integration
def test_completing_a_repair_never_revives_an_asset_that_left_repair(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    """Data written before the guards existed: an open repair on a dumped asset."""
    repair_id = _start_repair(client, auth_headers, available_asset.id)
    available_asset.status = "DUMPED"
    available_asset.dumped_at = date(2025, 7, 6)
    available_asset.dump_reason = "Scrap"
    db.commit()

    for path, body in (
        ("complete", {"returned_date": "2025-07-08"}),
        ("cancel", {"cancel_date": "2025-07-08", "reason": "Asset scrapped"}),
    ):
        response = client.post(f"/api/repairs/{repair_id}/{path}", headers=auth_headers, json=body)
        assert response.status_code == 400
        assert "not under repair" in response.json()["detail"]

    db.refresh(available_asset)
    assert available_asset.status == "DUMPED"


@pytest.mark.integration
def test_return_is_blocked_while_repair_is_open(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee, db: Session
):
    _assign(client, auth_headers, available_asset.id, employee_a.id)
    _start_repair(client, auth_headers, available_asset.id)

    response = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "return_date": "2025-07-06"},
    )
    assert response.status_code == 400
    assert "Complete or cancel the open repair" in response.json()["detail"]
    db.refresh(available_asset)
    assert available_asset.status == "UNDER_REPAIR"


@pytest.mark.integration
def test_complete_gives_asset_back_to_holder_by_default(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee, db: Session
):
    _assign(client, auth_headers, available_asset.id, employee_a.id)
    repair_id = _start_repair(client, auth_headers, available_asset.id)

    response = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-10"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["previous_status"] == "ASSIGNED"

    db.refresh(available_asset)
    assert available_asset.status == "ASSIGNED"
    open_asn = (
        db.query(AssetAssignment)
        .filter(AssetAssignment.asset_id == available_asset.id, AssetAssignment.returned_date.is_(None))
        .one()
    )
    assert open_asn.employee_id == employee_a.id


@pytest.mark.integration
def test_complete_without_restore_records_a_proper_return(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee, db: Session
):
    _assign(client, auth_headers, available_asset.id, employee_a.id)
    repair_id = _start_repair(client, auth_headers, available_asset.id)

    response = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-10", "restore_to_employee": False},
    )
    assert response.status_code == 200, response.text

    db.refresh(available_asset)
    assert available_asset.status == "AVAILABLE"
    returns = db.query(AssetReturn).filter(AssetReturn.asset_id == available_asset.id).all()
    assert len(returns) == 1
    assert returns[0].employee_id == employee_a.id
    assert returns[0].return_date == date(2025, 7, 10)
    assert _actions(db, available_asset.id)[-2:] == ["RECEIVED_FROM_REPAIR", "RETURNED"]

    listed = client.get("/api/returns", headers=auth_headers).json()
    assert any(r["asset_id"] == available_asset.id for r in listed)


@pytest.mark.integration
def test_cancel_repair_restores_status_and_cannot_be_completed_afterwards(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    repair_id = _start_repair(client, auth_headers, available_asset.id)

    cancel = client.post(
        f"/api/repairs/{repair_id}/cancel",
        headers=auth_headers,
        json={"cancel_date": "2025-07-06", "reason": "Fixed in house"},
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "Cancelled"
    assert "Cancelled: Fixed in house" in cancel.json()["remarks"]

    db.refresh(available_asset)
    assert available_asset.status == "AVAILABLE"
    assert _actions(db, available_asset.id)[-1] == "REPAIR_CANCELLED"

    again = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-07"},
    )
    assert again.status_code == 400
    assert "cancelled" in again.json()["detail"].lower()

    detail = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers).json()
    assert detail["repair_summary"]["count"] == 0


@pytest.mark.integration
def test_cancel_repair_keeps_assignment_by_default(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee, db: Session
):
    _assign(client, auth_headers, available_asset.id, employee_a.id)
    repair_id = _start_repair(client, auth_headers, available_asset.id)

    cancel = client.post(
        f"/api/repairs/{repair_id}/cancel",
        headers=auth_headers,
        json={"cancel_date": "2025-07-06", "reason": "Not needed"},
    )
    assert cancel.status_code == 200, cancel.text
    db.refresh(available_asset)
    assert available_asset.status == "ASSIGNED"


@pytest.mark.integration
def test_complete_rejects_free_text_status(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    repair_id = _start_repair(client, auth_headers, available_asset.id)
    response = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-08", "status": "Cancelled"},
    )
    assert response.status_code == 422
    db.refresh(available_asset)
    assert available_asset.status == "UNDER_REPAIR"
    assert db.query(AssetRepair).filter(AssetRepair.id == repair_id).one().status == "In Progress"


@pytest.mark.integration
def test_repair_dates_are_validated_with_clear_errors(
    client: TestClient, auth_headers: dict, available_asset: Asset, db: Session
):
    repair_id = _start_repair(client, auth_headers, available_asset.id, repair_date="2025-07-05")

    early = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-01"},
    )
    assert early.status_code == 400
    assert "cannot be before the repair date" in early.json()["detail"]

    future = (date.today() + timedelta(days=2)).isoformat()
    later = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={"returned_date": future},
    )
    assert later.status_code == 422

    negative = client.put(
        f"/api/repairs/{repair_id}",
        headers=auth_headers,
        json={"repair_cost": -5},
    )
    assert negative.status_code == 422

    db.refresh(available_asset)
    assert available_asset.status == "UNDER_REPAIR"


@pytest.mark.integration
def test_return_and_reassign_dates_cannot_precede_assignment(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    employee_a: Employee,
    employee_b: Employee,
    db: Session,
):
    _assign(client, auth_headers, available_asset.id, employee_a.id, when="2025-07-10")

    ret = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "return_date": "2025-07-01"},
    )
    assert ret.status_code == 400
    assert "cannot be before the assignment date" in ret.json()["detail"]

    reassign = client.post(
        "/api/reassign",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "new_employee_id": employee_b.id,
            "reassignment_date": "2025-07-01",
        },
    )
    assert reassign.status_code == 400

    ok = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "return_date": "2025-07-20"},
    )
    assert ok.status_code == 201, ok.text

    overlap = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "employee_id": employee_b.id, "assigned_date": "2025-07-15"},
    )
    assert overlap.status_code == 400
    assert "previous return date" in overlap.json()["detail"]


@pytest.mark.integration
def test_lifecycle_condition_must_be_a_known_value(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee
):
    response = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "employee_id": employee_a.id,
            "assigned_date": "2025-07-01",
            "condition": "Shiny",
        },
    )
    assert response.status_code == 422
