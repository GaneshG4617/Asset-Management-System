"""Unit tests for reassignment and dump lifecycle services."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetHistory
from app.models.employee import Employee
from app.schemas.asset import DumpRequest, ReassignRequest
from app.services.lifecycle import dump_asset, reassign_asset


@pytest.mark.unit
def test_reassign_closes_old_and_creates_new_assignment(
    db: Session, assigned_asset: Asset, employee_a: Employee, employee_b: Employee
):
    old_asn = (
        db.query(AssetAssignment)
        .filter(
            AssetAssignment.asset_id == assigned_asset.id,
            AssetAssignment.returned_date.is_(None),
        )
        .one()
    )
    assert old_asn.employee_id == employee_a.id

    new_asn = reassign_asset(
        db,
        ReassignRequest(
            asset_id=assigned_asset.id,
            new_employee_id=employee_b.id,
            reassignment_date=date(2025, 8, 1),
            reason="Team transfer",
            condition="Refurbished",
        ),
        performed_by="Admin User",
    )

    db.refresh(assigned_asset)
    db.refresh(old_asn)
    assert assigned_asset.status == "ASSIGNED"
    assert old_asn.returned_date == date(2025, 8, 1)
    assert new_asn.employee_id == employee_b.id
    assert new_asn.returned_date is None
    assert new_asn.remarks == "Team transfer"

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == assigned_asset.id, AssetHistory.action == "REASSIGNED")
        .all()
    )
    assert len(history) == 1
    assert history[0].from_employee_id == employee_a.id
    assert history[0].to_employee_id == employee_b.id
    assert employee_a.name in history[0].description
    assert employee_b.name in history[0].description


@pytest.mark.unit
def test_cannot_reassign_available_asset(
    db: Session, available_asset: Asset, employee_b: Employee
):
    with pytest.raises(HTTPException) as exc:
        reassign_asset(
            db,
            ReassignRequest(
                asset_id=available_asset.id,
                new_employee_id=employee_b.id,
                reassignment_date=date(2025, 8, 1),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "ASSIGNED" in exc.value.detail


@pytest.mark.unit
def test_cannot_reassign_to_inactive_employee(
    db: Session, assigned_asset: Asset, inactive_employee: Employee
):
    with pytest.raises(HTTPException) as exc:
        reassign_asset(
            db,
            ReassignRequest(
                asset_id=assigned_asset.id,
                new_employee_id=inactive_employee.id,
                reassignment_date=date(2025, 8, 1),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "not active" in exc.value.detail.lower()


@pytest.mark.unit
def test_cannot_reassign_to_nonexistent_employee(db: Session, assigned_asset: Asset):
    with pytest.raises(HTTPException) as exc:
        reassign_asset(
            db,
            ReassignRequest(
                asset_id=assigned_asset.id,
                new_employee_id=99999,
                reassignment_date=date(2025, 8, 1),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 404


@pytest.mark.unit
def test_cannot_reassign_to_same_employee(
    db: Session, assigned_asset: Asset, employee_a: Employee
):
    with pytest.raises(HTTPException) as exc:
        reassign_asset(
            db,
            ReassignRequest(
                asset_id=assigned_asset.id,
                new_employee_id=employee_a.id,
                reassignment_date=date(2025, 8, 1),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "same" in exc.value.detail.lower()


@pytest.mark.unit
def test_dump_asset_sets_status_and_history(db: Session, available_asset: Asset):
    dumped = dump_asset(
        db,
        DumpRequest(
            asset_id=available_asset.id,
            dump_date=date(2025, 9, 1),
            reason="Obsolete hardware",
            condition="Obsolete",
            remarks="Recycled",
        ),
        performed_by="Admin User",
    )

    assert dumped.status == "DUMPED"
    assert dumped.dumped_at == date(2025, 9, 1)
    assert dumped.dump_reason == "Obsolete hardware"
    assert dumped.condition == "Obsolete"
    assert dumped.notes and "Recycled" in dumped.notes

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == available_asset.id, AssetHistory.action == "DUMPED")
        .all()
    )
    assert len(history) == 1
    assert "Obsolete hardware" in history[0].description


@pytest.mark.unit
def test_dump_closes_active_assignment(
    db: Session, assigned_asset: Asset, employee_a: Employee
):
    dump_asset(
        db,
        DumpRequest(
            asset_id=assigned_asset.id,
            dump_date=date(2025, 9, 2),
            reason="Damaged beyond repair",
            condition="Beyond Repair",
        ),
        performed_by="Admin User",
    )
    db.refresh(assigned_asset)
    assert assigned_asset.status == "DUMPED"
    asn = db.query(AssetAssignment).filter(AssetAssignment.asset_id == assigned_asset.id).one()
    assert asn.returned_date == date(2025, 9, 2)

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == assigned_asset.id, AssetHistory.action == "DUMPED")
        .one()
    )
    assert history.from_employee_id == employee_a.id


@pytest.mark.unit
def test_cannot_dump_already_dumped_asset(db: Session, dumped_asset: Asset):
    with pytest.raises(HTTPException) as exc:
        dump_asset(
            db,
            DumpRequest(
                asset_id=dumped_asset.id,
                dump_date=date(2025, 9, 3),
                reason="Again",
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "already dumped" in exc.value.detail.lower()


@pytest.mark.unit
def test_dumped_asset_cannot_be_assigned(
    db: Session, dumped_asset: Asset, employee_a: Employee
):
    from app.schemas.asset import AssignRequest
    from app.services.lifecycle import assign_asset

    with pytest.raises(HTTPException) as exc:
        assign_asset(
            db,
            AssignRequest(
                asset_id=dumped_asset.id,
                employee_id=employee_a.id,
                assigned_date=date(2025, 9, 4),
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
