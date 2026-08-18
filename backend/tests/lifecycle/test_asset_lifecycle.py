"""
End-to-end asset lifecycle test covering the full happy path and history.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import (
    Asset,
    AssetAssignment,
    AssetHistory,
    AssetRepair,
    AssetReturn,
    AssetType,
)
from app.models.employee import Employee


def _history_actions(db: Session, asset_id: int) -> list[str]:
    rows = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == asset_id)
        .order_by(AssetHistory.id.asc())
        .all()
    )
    return [r.action for r in rows]


@pytest.mark.lifecycle
def test_complete_asset_lifecycle(
    client: TestClient,
    auth_headers: dict,
    db: Session,
    asset_type_laptop: AssetType,
):
    # 1) Create Vendor
    vendor_resp = client.post(
        "/api/vendors",
        headers=auth_headers,
        json={
            "vendor_code": "VEN-LC-01",
            "name": "Lifecycle Vendor",
            "email": "lifecycle.vendor@example.com",
            "status": "Active",
        },
    )
    assert vendor_resp.status_code == 201, vendor_resp.text
    vendor_id = vendor_resp.json()["id"]

    # 2) Create Employee A
    emp_a_resp = client.post(
        "/api/employees",
        headers=auth_headers,
        json={
            "employee_code": "EMP-A",
            "name": "Employee A",
            "email": "employee.a@company.com",
            "department": "Engineering",
            "designation": "Engineer",
            "location": "Mumbai",
            "status": "Active",
        },
    )
    assert emp_a_resp.status_code == 201, emp_a_resp.text
    emp_a_id = emp_a_resp.json()["id"]

    # 3) Create Employee B
    emp_b_resp = client.post(
        "/api/employees",
        headers=auth_headers,
        json={
            "employee_code": "EMP-B",
            "name": "Employee B",
            "email": "employee.b@company.com",
            "department": "Support",
            "designation": "Executive",
            "location": "Pune",
            "status": "Active",
        },
    )
    assert emp_b_resp.status_code == 201, emp_b_resp.text
    emp_b_id = emp_b_resp.json()["id"]

    # 4) Create Asset
    asset_resp = client.post(
        "/api/assets",
        headers=auth_headers,
        json={
            "asset_type_id": asset_type_laptop.id,
            "vendor_id": vendor_id,
            "brand": "Dell",
            "model": "Latitude Lifecycle",
            "serial_number": "SN-LIFECYCLE-001",
            "purchase_date": "2025-01-01",
            "purchase_cost": "70000.00",
            "received_date": "2025-01-05",
            "location": "Mumbai",
            "condition": "New",
            "specifications": {"processor": "i5", "ram": "16 GB"},
        },
    )
    assert asset_resp.status_code == 201, asset_resp.text
    asset = asset_resp.json()
    asset_id = asset["id"]
    assert asset["status"] == "AVAILABLE"
    assert asset["asset_code"].startswith("AST-CPU-")

    # 5) Assign to Employee A
    assign_resp = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "employee_id": emp_a_id,
            "assigned_date": "2025-02-01",
            "condition": "Refurbished",
        },
    )
    assert assign_resp.status_code == 201, assign_resp.text
    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "ASSIGNED"
    assert detail["current_assignment"]["employee_id"] == emp_a_id

    # 6) Return Asset
    return_resp = client.post(
        "/api/returns",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "return_date": "2025-03-01",
            "condition": "Refurbished",
            "accessories": {"charger": True},
        },
    )
    assert return_resp.status_code == 201, return_resp.text
    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "AVAILABLE"
    assert detail["current_assignment"] is None

    # 7) Assign again then reassign to Employee B
    assign2 = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "employee_id": emp_a_id,
            "assigned_date": "2025-03-10",
        },
    )
    assert assign2.status_code == 201, assign2.text

    reassign_resp = client.post(
        "/api/reassign",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "new_employee_id": emp_b_id,
            "reassignment_date": "2025-04-01",
            "reason": "Project transfer",
        },
    )
    assert reassign_resp.status_code == 201, reassign_resp.text
    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "ASSIGNED"
    assert detail["current_assignment"]["employee_id"] == emp_b_id

    # 8) Return Asset
    return2 = client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": asset_id, "return_date": "2025-05-01", "condition": "Fair"},
    )
    assert return2.status_code == 201, return2.text
    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "AVAILABLE"

    # 9) Send for Repair
    repair_resp = client.post(
        "/api/repairs",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "repair_date": "2025-06-01",
            "problem": "Hinge loose",
            "repair_vendor": "FixHub",
            "repair_cost": "1200.00",
        },
    )
    assert repair_resp.status_code == 201, repair_resp.text
    repair_id = repair_resp.json()["id"]
    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "UNDER_REPAIR"

    # 10) Complete Repair
    complete_resp = client.post(
        f"/api/repairs/{repair_id}/complete",
        headers=auth_headers,
        json={
            "returned_date": "2025-06-15",
            "repair_cost": "1500.00",
            "status": "Completed",
            "restore_to_employee": False,
        },
    )
    assert complete_resp.status_code == 200, complete_resp.text
    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "AVAILABLE"

    # 11) Dump / Dispose
    dump_resp = client.post(
        "/api/dump",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "dump_date": "2025-07-01",
            "reason": "End of lifecycle",
            "condition": "Obsolete",
            "remarks": "Final disposal",
        },
    )
    assert dump_resp.status_code == 200, dump_resp.text
    assert dump_resp.json()["status"] == "DUMPED"

    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    assert detail["status"] == "DUMPED"

    # Data consistency checks
    db.expire_all()
    asset_row = db.query(Asset).filter(Asset.id == asset_id).one()
    assert asset_row.status == "DUMPED"
    assert asset_row.dump_reason == "End of lifecycle"

    assignments = db.query(AssetAssignment).filter(AssetAssignment.asset_id == asset_id).all()
    assert len(assignments) >= 3
    assert all(a.returned_date is not None for a in assignments)

    returns = db.query(AssetReturn).filter(AssetReturn.asset_id == asset_id).all()
    assert len(returns) == 2

    repairs = db.query(AssetRepair).filter(AssetRepair.asset_id == asset_id).all()
    assert len(repairs) == 1
    assert repairs[0].status == "Completed"

    actions = _history_actions(db, asset_id)
    for expected in (
        "PURCHASED",
        "RECEIVED",
        "ADDED_TO_INVENTORY",
        "ASSIGNED",
        "RETURNED",
        "REASSIGNED",
        "SENT_FOR_REPAIR",
        "RECEIVED_FROM_REPAIR",
        "DUMPED",
    ):
        assert expected in actions, f"Missing history action: {expected} in {actions}"

    # Protection: dumped cannot be assigned
    blocked = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "employee_id": emp_a_id,
            "assigned_date": "2025-08-01",
        },
    )
    assert blocked.status_code == 400


@pytest.mark.lifecycle
def test_asset_history_records_lifecycle_events(
    client: TestClient,
    auth_headers: dict,
    available_asset: Asset,
    employee_a: Employee,
    employee_b: Employee,
):
    asset_id = available_asset.id

    client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "employee_id": employee_a.id,
            "assigned_date": "2025-02-01",
        },
    )
    client.post(
        "/api/reassign",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "new_employee_id": employee_b.id,
            "reassignment_date": "2025-02-15",
            "reason": "Coverage",
        },
    )
    client.post(
        "/api/returns",
        headers=auth_headers,
        json={"asset_id": asset_id, "return_date": "2025-03-01"},
    )
    repair = client.post(
        "/api/repairs",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "repair_date": "2025-03-10",
            "problem": "Fan",
        },
    ).json()
    client.post(
        f"/api/repairs/{repair['id']}/complete",
        headers=auth_headers,
        json={"returned_date": "2025-03-20", "restore_to_employee": False},
    )
    client.put(
        f"/api/assets/{asset_id}",
        headers=auth_headers,
        json={"location": "Warehouse B"},
    )
    client.post(
        "/api/dump",
        headers=auth_headers,
        json={
            "asset_id": asset_id,
            "dump_date": "2025-04-01",
            "reason": "Retired",
            "condition": "Obsolete",
        },
    )

    detail = client.get(f"/api/assets/{asset_id}", headers=auth_headers).json()
    history = detail["history"]
    actions = [h["action"] for h in history]

    assert "ASSIGNED" in actions
    assert "REASSIGNED" in actions
    assert "RETURNED" in actions
    assert "SENT_FOR_REPAIR" in actions
    assert "RECEIVED_FROM_REPAIR" in actions
    assert "DUMPED" in actions

    assigned = next(h for h in history if h["action"] == "ASSIGNED")
    assert assigned["to_employee_name"] == employee_a.name
    assert assigned["performed_by"] is not None
    assert assigned["timestamp"] is not None

    reassigned = next(h for h in history if h["action"] == "REASSIGNED")
    assert reassigned["from_employee_name"] == employee_a.name
    assert reassigned["to_employee_name"] == employee_b.name
    assert "Coverage" in reassigned["description"]

    dumped = next(h for h in history if h["action"] == "DUMPED")
    assert "Retired" in dumped["description"]

    idx = {
        action: actions.index(action)
        for action in ("ASSIGNED", "REASSIGNED", "RETURNED", "DUMPED")
    }
    assert idx["ASSIGNED"] < idx["REASSIGNED"] < idx["RETURNED"] < idx["DUMPED"]
