"""API integration tests for assignments, returns, reassign, repairs, dump."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetHistory, AssetRepair
from app.models.employee import Employee


@pytest.mark.integration
def test_assign_available_asset_via_api(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    employee_a: Employee,
    db: Session,
):
    response = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "employee_id": employee_a.id,
            "assigned_date": "2025-05-01",
            "condition": "Refurbished",
            "remarks": "Onboarding kit",
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["employee_code"] == "EMP001"
    assert data["is_current"] is True

    db.refresh(available_asset)
    assert available_asset.status == "ASSIGNED"


@pytest.mark.integration
def test_cannot_assign_already_assigned_via_api(
    client: TestClient,
    auth_headers: dict,
    assigned_asset: Asset,
    employee_b: Employee,
):
    response = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": assigned_asset.id,
            "employee_id": employee_b.id,
            "assigned_date": "2025-05-02",
        },
    )
    assert response.status_code == 400


@pytest.mark.integration
def test_return_assigned_asset_via_api(
    client: TestClient,
    auth_headers: dict,
    assigned_asset: Asset,
    db: Session,
):
    response = client.post(
        "/api/returns",
        headers=auth_headers,
        json={
            "asset_id": assigned_asset.id,
            "return_date": "2025-06-01",
            "condition": "Refurbished",
            "accessories": {"charger": True},
            "remarks": "OK",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["accessories"]["charger"] is True

    db.refresh(assigned_asset)
    assert assigned_asset.status == "AVAILABLE"


@pytest.mark.integration
def test_reassign_via_api(
    client: TestClient,
    auth_headers: dict,
    assigned_asset: Asset,
    employee_a: Employee,
    employee_b: Employee,
    db: Session,
):
    response = client.post(
        "/api/reassign",
        headers=auth_headers,
        json={
            "asset_id": assigned_asset.id,
            "new_employee_id": employee_b.id,
            "reassignment_date": "2025-08-01",
            "reason": "Dept move",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["employee_id"] == employee_b.id

    assignments = (
        db.query(AssetAssignment)
        .filter(AssetAssignment.asset_id == assigned_asset.id)
        .order_by(AssetAssignment.id)
        .all()
    )
    assert len(assignments) == 2
    assert assignments[0].employee_id == employee_a.id
    assert assignments[0].returned_date is not None
    assert assignments[1].employee_id == employee_b.id
    assert assignments[1].returned_date is None


@pytest.mark.integration
def test_repair_lifecycle_via_api(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    db: Session,
):
    start = client.post(
        "/api/repairs",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "repair_date": "2025-07-01",
            "problem": "Battery swollen",
            "repair_vendor": "BatteryPro",
            "repair_cost": "3000.00",
        },
    )
    assert start.status_code == 201, start.text
    repair_id = start.json()["id"]

    db.refresh(available_asset)
    assert available_asset.status == "UNDER_REPAIR"

    complete = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={
            "returned_date": "2025-07-10",
            "repair_cost": "3500.00",
            "status": "Completed",
            "restore_to_employee": False,
        },
    )
    assert complete.status_code == 200, complete.text
    assert complete.json()["status"] == "Completed"
    assert complete.json()["repair_cost"] == "3500.00"

    db.refresh(available_asset)
    assert available_asset.status == "AVAILABLE"


@pytest.mark.integration
def test_cannot_complete_nonexistent_repair(client: TestClient, auth_headers: dict):
    response = client.post(
        "/api/repairs/99999/complete",
        headers=auth_headers,
        json={"returned_date": "2025-07-10"},
    )
    assert response.status_code == 404


@pytest.mark.integration
def test_dump_asset_via_api(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    db: Session,
):
    response = client.post(
        "/api/dump",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "dump_date": "2025-09-01",
            "reason": "End of life",
            "condition": "Obsolete",
            "remarks": "Scrapped",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "DUMPED"

    db.refresh(available_asset)
    assert available_asset.status == "DUMPED"
    assert available_asset.dump_reason == "End of life"

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == available_asset.id, AssetHistory.action == "DUMPED")
        .all()
    )
    assert len(history) == 1


@pytest.mark.integration
def test_dumped_asset_cannot_be_sent_for_repair(
    client: TestClient, auth_headers: dict, dumped_asset: Asset
):
    response = client.post(
        "/api/repairs",
        headers=auth_headers,
        json={
            "asset_id": dumped_asset.id,
            "repair_date": "2025-09-05",
            "problem": "Should fail",
        },
    )
    assert response.status_code == 400


@pytest.mark.integration
def test_list_assignments_returns_and_repairs(
    client: TestClient,
    auth_headers: dict,
    assigned_asset: Asset,
):
    asn = client.get("/api/assignments", headers=auth_headers)
    assert asn.status_code == 200
    assert any(r["asset_id"] == assigned_asset.id for r in asn.json())

    ret = client.get("/api/returns", headers=auth_headers)
    assert ret.status_code == 200

    repairs = client.get("/api/repairs", headers=auth_headers)
    assert repairs.status_code == 200


@pytest.mark.integration
def test_assign_to_team_via_api(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    employee_a: Employee,
    employee_c: Employee,
    db: Session,
):
    response = client.post(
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
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["assignment_kind"] == "team"
    assert data["employee_name"] == "Team: Engineering"
    assert {m["id"] for m in data["members"]} == {employee_a.id, employee_c.id}

    detail = client.get(f"/api/employees/{employee_c.id}", headers=auth_headers)
    assert detail.status_code == 200
    codes = [a["asset_code"] for a in detail.json()["assigned_assets"]]
    assert available_asset.asset_code in codes

    returned = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "return_date": "2025-06-01", "condition": "Refurbished"},
    )
    assert returned.status_code == 201, returned.text
    assert "Engineering" in returned.json()["employee_name"]
    db.refresh(available_asset)
    assert available_asset.status == "AVAILABLE"


@pytest.mark.integration
def test_update_team_members_via_api(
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
    assignment_id = created.json()["id"]

    same = client.patch(
        f"/api/assignments/{assignment_id}/members",
        headers=auth_headers,
        json={"member_ids": [employee_a.id, employee_c.id]},
    )
    assert same.status_code == 200, same.text
    assert {m["id"] for m in same.json()["members"]} == {employee_a.id, employee_c.id}

    reduced = client.patch(
        f"/api/assignments/{assignment_id}/members",
        headers=auth_headers,
        json={"member_ids": [employee_c.id]},
    )
    assert reduced.status_code == 200, reduced.text
    assert [m["id"] for m in reduced.json()["members"]] == [employee_c.id]


@pytest.mark.integration
def test_assign_and_return_keep_the_condition_unless_one_is_chosen(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a, employee_b, db: Session
):
    from app.models.asset import AssetAssignment, AssetReturn

    available_asset.condition = "New"
    db.commit()

    assigned = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "employee_id": employee_a.id, "assigned_date": "2025-07-01"},
    )
    assert assigned.status_code == 201, assigned.text
    db.refresh(available_asset)
    assert available_asset.condition == "New"
    # The assignment records the condition the asset was actually handed over in.
    assert db.query(AssetAssignment).filter(AssetAssignment.asset_id == available_asset.id).one().condition == "New"

    reassigned = client.post(
        "/api/reassign",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "new_employee_id": employee_b.id,
            "reassignment_date": "2025-07-05",
            "condition": "Fair",
        },
    )
    assert reassigned.status_code == 201, reassigned.text
    db.refresh(available_asset)
    assert available_asset.condition == "Fair"

    returned = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "return_date": "2025-07-10"},
    )
    assert returned.status_code == 201, returned.text
    db.refresh(available_asset)
    assert available_asset.condition == "Fair"
    assert db.query(AssetReturn).filter(AssetReturn.asset_id == available_asset.id).one().condition == "Fair"
