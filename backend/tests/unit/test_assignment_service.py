"""Unit tests for asset assignment lifecycle service."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetHistory
from app.models.employee import Employee
from app.schemas.asset import AssignRequest
from app.services.lifecycle import assign_asset


@pytest.mark.unit
def test_available_asset_can_be_assigned(
    db: Session, available_asset: Asset, employee_a: Employee
):
    asn = assign_asset(
        db,
        AssignRequest(
            asset_id=available_asset.id,
            employee_id=employee_a.id,
            assigned_date=date(2025, 5, 1),
            condition="Refurbished",
            remarks="Desk setup",
        ),
        performed_by="Admin User",
    )

    db.refresh(available_asset)
    assert available_asset.status == "ASSIGNED"
    assert asn.employee_id == employee_a.id
    assert asn.assigned_date == date(2025, 5, 1)
    assert asn.returned_date is None
    assert asn.assignment_code.startswith("ASN-")
    assert asn.remarks == "Desk setup"

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == available_asset.id, AssetHistory.action == "ASSIGNED")
        .all()
    )
    assert len(history) == 1
    assert employee_a.name in history[0].description
    assert history[0].to_employee_id == employee_a.id


@pytest.mark.unit
def test_cannot_assign_already_assigned_asset(
    db: Session, assigned_asset: Asset, employee_b: Employee
):
    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=assigned_asset.id,
                employee_id=employee_b.id,
                assigned_date=date(2025, 5, 2),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "AVAILABLE" in exc.value.detail


@pytest.mark.unit
def test_cannot_assign_dumped_asset(
    db: Session, dumped_asset: Asset, employee_a: Employee
):
    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=dumped_asset.id,
                employee_id=employee_a.id,
                assigned_date=date(2025, 5, 2),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "dumped" in exc.value.detail.lower()


@pytest.mark.unit
def test_cannot_assign_invalid_asset(db: Session, employee_a: Employee):
    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=99999,
                employee_id=employee_a.id,
                assigned_date=date(2025, 5, 2),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 404


@pytest.mark.unit
def test_cannot_assign_to_nonexistent_employee(db: Session, available_asset: Asset):
    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=available_asset.id,
                employee_id=99999,
                assigned_date=date(2025, 5, 2),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 404
    assert "Employee" in exc.value.detail


@pytest.mark.unit
def test_cannot_assign_to_inactive_employee(
    db: Session, available_asset: Asset, inactive_employee: Employee
):
    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=available_asset.id,
                employee_id=inactive_employee.id,
                assigned_date=date(2025, 5, 2),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "not active" in exc.value.detail.lower()


@pytest.mark.unit
def test_assignment_creates_assignment_record(
    db: Session, available_asset: Asset, employee_a: Employee
):
    assign_asset(
        db,
        AssignRequest(
            asset_id=available_asset.id,
            employee_id=employee_a.id,
            assigned_date=date(2025, 5, 3),
        ),
        performed_by="Admin User",
    )
    rows = db.query(AssetAssignment).filter(AssetAssignment.asset_id == available_asset.id).all()
    assert len(rows) == 1
    assert rows[0].returned_date is None


@pytest.mark.unit
def test_assign_to_team_members(
    db: Session, available_asset: Asset, employee_a: Employee, employee_c: Employee
):
    asn = assign_asset(
        db,
        AssignRequest(
            asset_id=available_asset.id,
            kind="team",
            team_department="Engineering",
            member_ids=[employee_a.id, employee_c.id],
            assigned_date=date(2025, 5, 10),
        ),
        performed_by="Admin User",
    )
    db.refresh(available_asset)
    assert available_asset.status == "ASSIGNED"
    assert asn.assignment_kind == "team"
    assert asn.employee_id is None
    assert asn.team_department == "Engineering"
    assert {m.employee_id for m in asn.members} == {employee_a.id, employee_c.id}

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == available_asset.id, AssetHistory.action == "ASSIGNED")
        .all()
    )
    assert any("team Engineering" in h.description for h in history)


@pytest.mark.unit
def test_assign_to_team_ignores_department_whitespace(
    db: Session, available_asset: Asset, employee_a: Employee, employee_c: Employee
):
    employee_c.department = "Engineering "
    db.commit()

    asn = assign_asset(
        db,
        AssignRequest(
            asset_id=available_asset.id,
            kind="team",
            team_department="  engineering",
            member_ids=[employee_a.id, employee_c.id],
            assigned_date=date(2025, 5, 10),
        ),
        performed_by="Admin User",
    )

    assert asn.team_department == "Engineering"
    assert {m.employee_id for m in asn.members} == {employee_a.id, employee_c.id}


@pytest.mark.unit
def test_cannot_assign_team_member_from_other_department(
    db: Session, available_asset: Asset, employee_a: Employee, employee_b: Employee
):
    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=available_asset.id,
                kind="team",
                team_department="Engineering",
                member_ids=[employee_a.id, employee_b.id],
                assigned_date=date(2025, 5, 10),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400


@pytest.mark.unit
def test_team_assign_request_ignores_null_employee_and_blank_member_ids():
    body = AssignRequest.model_validate(
        {
            "asset_id": 8,
            "kind": "team",
            "employee_id": None,
            "team_department": "AIML",
            "member_ids": [261, None, "", 262],
            "assigned_date": "2026-08-21",
        }
    )
    assert body.employee_id is None
    assert body.member_ids == [261, 262]
    assert body.kind == "team"
