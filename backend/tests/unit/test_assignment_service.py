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
