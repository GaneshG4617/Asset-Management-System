"""Unit tests for repair lifecycle service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetHistory, AssetRepair
from app.models.employee import Employee
from app.schemas.asset import AssignRequest, RepairComplete, RepairCreate
from app.services.lifecycle import assign_asset, complete_repair, start_repair


@pytest.mark.unit
def test_start_repair_on_available_asset(db: Session, available_asset: Asset):
    repair = start_repair(
        db,
        RepairCreate(
            asset_id=available_asset.id,
            repair_date=date(2025, 7, 1),
            problem="Fan noise",
            repair_vendor="FixIt Co",
            repair_cost=Decimal("1500.00"),
            remarks="Urgent",
        ),
        performed_by="Admin User",
    )

    db.refresh(available_asset)
    assert available_asset.status == "UNDER_REPAIR"
    assert repair.status == "In Progress"
    assert repair.problem == "Fan noise"
    assert repair.previous_status == "AVAILABLE"
    assert repair.repair_vendor == "FixIt Co"
    assert repair.repair_cost == Decimal("1500.00")

    history = (
        db.query(AssetHistory)
        .filter(
            AssetHistory.asset_id == available_asset.id,
            AssetHistory.action == "SENT_FOR_REPAIR",
        )
        .all()
    )
    assert len(history) == 1
    assert "Fan noise" in history[0].description


@pytest.mark.unit
def test_start_repair_on_assigned_asset(db: Session, assigned_asset: Asset):
    repair = start_repair(
        db,
        RepairCreate(
            asset_id=assigned_asset.id,
            repair_date=date(2025, 7, 2),
            problem="Keyboard failure",
        ),
        performed_by="Admin User",
    )
    db.refresh(assigned_asset)
    assert assigned_asset.status == "UNDER_REPAIR"
    assert repair.previous_status == "ASSIGNED"
    # Active assignment remains until complete_repair decides
    asn = (
        db.query(AssetAssignment)
        .filter(
            AssetAssignment.asset_id == assigned_asset.id,
            AssetAssignment.returned_date.is_(None),
        )
        .first()
    )
    assert asn is not None


@pytest.mark.unit
def test_cannot_start_repair_for_dumped_asset(db: Session, dumped_asset: Asset):
    with pytest.raises(HTTPException) as exc:
        start_repair(
            db,
            RepairCreate(
                asset_id=dumped_asset.id,
                repair_date=date(2025, 7, 1),
                problem="Broken",
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "DUMPED" in exc.value.detail


@pytest.mark.unit
def test_cannot_start_repair_when_already_under_repair(
    db: Session, under_repair_asset: Asset
):
    with pytest.raises(HTTPException) as exc:
        start_repair(
            db,
            RepairCreate(
                asset_id=under_repair_asset.id,
                repair_date=date(2025, 7, 1),
                problem="Another issue",
            ),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "UNDER_REPAIR" in exc.value.detail


@pytest.mark.unit
def test_complete_repair_sets_available_by_default(
    db: Session, available_asset: Asset
):
    repair = start_repair(
        db,
        RepairCreate(
            asset_id=available_asset.id,
            repair_date=date(2025, 7, 1),
            problem="Battery",
            repair_cost=Decimal("2000"),
        ),
        performed_by="Admin User",
    )
    completed = complete_repair(
        db,
        repair.id,
        RepairComplete(
            returned_date=date(2025, 7, 10),
            repair_cost=Decimal("2500"),
            status="Completed",
            remarks="Replaced battery",
            restore_to_employee=False,
        ),
        performed_by="Admin User",
    )

    db.refresh(available_asset)
    assert available_asset.status == "AVAILABLE"
    assert completed.status == "Completed"
    assert completed.returned_date == date(2025, 7, 10)
    assert completed.repair_cost == Decimal("2500")
    assert completed.remarks == "Replaced battery"

    history = (
        db.query(AssetHistory)
        .filter(
            AssetHistory.asset_id == available_asset.id,
            AssetHistory.action == "RECEIVED_FROM_REPAIR",
        )
        .all()
    )
    assert len(history) == 1
    assert "AVAILABLE" in history[0].description


@pytest.mark.unit
def test_complete_repair_restore_to_employee_true(
    db: Session, available_asset: Asset, employee_a: Employee
):
    assign_asset(
        db,
        AssignRequest(
            asset_id=available_asset.id,
            employee_id=employee_a.id,
            assigned_date=date(2025, 7, 1),
        ),
        performed_by="Admin User",
    )
    repair = start_repair(
        db,
        RepairCreate(
            asset_id=available_asset.id,
            repair_date=date(2025, 7, 5),
            problem="Overheating",
        ),
        performed_by="Admin User",
    )
    complete_repair(
        db,
        repair.id,
        RepairComplete(
            returned_date=date(2025, 7, 15),
            restore_to_employee=True,
        ),
        performed_by="Admin User",
    )

    db.refresh(available_asset)
    assert available_asset.status == "ASSIGNED"
    asn = (
        db.query(AssetAssignment)
        .filter(
            AssetAssignment.asset_id == available_asset.id,
            AssetAssignment.returned_date.is_(None),
        )
        .first()
    )
    assert asn is not None
    assert asn.employee_id == employee_a.id


@pytest.mark.unit
def test_complete_repair_restore_to_employee_false_closes_assignment(
    db: Session, available_asset: Asset, employee_a: Employee
):
    assign_asset(
        db,
        AssignRequest(
            asset_id=available_asset.id,
            employee_id=employee_a.id,
            assigned_date=date(2025, 7, 1),
        ),
        performed_by="Admin User",
    )
    repair = start_repair(
        db,
        RepairCreate(
            asset_id=available_asset.id,
            repair_date=date(2025, 7, 5),
            problem="Overheating",
        ),
        performed_by="Admin User",
    )
    complete_repair(
        db,
        repair.id,
        RepairComplete(
            returned_date=date(2025, 7, 15),
            restore_to_employee=False,
        ),
        performed_by="Admin User",
    )

    db.refresh(available_asset)
    assert available_asset.status == "AVAILABLE"
    active = (
        db.query(AssetAssignment)
        .filter(
            AssetAssignment.asset_id == available_asset.id,
            AssetAssignment.returned_date.is_(None),
        )
        .first()
    )
    assert active is None


@pytest.mark.unit
def test_cannot_complete_nonexistent_repair(db: Session):
    with pytest.raises(HTTPException) as exc:
        complete_repair(
            db,
            99999,
            RepairComplete(returned_date=date(2025, 7, 15)),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 404


@pytest.mark.unit
def test_cannot_complete_already_completed_repair(
    db: Session, available_asset: Asset
):
    repair = start_repair(
        db,
        RepairCreate(
            asset_id=available_asset.id,
            repair_date=date(2025, 7, 1),
            problem="Crack",
        ),
        performed_by="Admin User",
    )
    complete_repair(
        db,
        repair.id,
        RepairComplete(returned_date=date(2025, 7, 10)),
        performed_by="Admin User",
    )
    with pytest.raises(HTTPException) as exc:
        complete_repair(
            db,
            repair.id,
            RepairComplete(returned_date=date(2025, 7, 11)),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "already completed" in exc.value.detail.lower()


@pytest.mark.unit
def test_repair_record_is_created(db: Session, available_asset: Asset):
    start_repair(
        db,
        RepairCreate(
            asset_id=available_asset.id,
            repair_date=date(2025, 7, 1),
            problem="Port broken",
        ),
        performed_by="Admin User",
    )
    assert db.query(AssetRepair).filter(AssetRepair.asset_id == available_asset.id).count() == 1
