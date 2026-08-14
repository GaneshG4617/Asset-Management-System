"""Unit tests for asset return lifecycle service."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetHistory, AssetReturn
from app.schemas.asset import ReturnRequest
from app.services.lifecycle import return_asset


@pytest.mark.unit
def test_returning_assigned_asset_closes_active_assignment(
    db: Session, assigned_asset: Asset
):
    ret = return_asset(
        db,
        ReturnRequest(
            asset_id=assigned_asset.id,
            return_date=date(2025, 6, 1),
            condition="Fair",
            accessories={"charger": True, "bag": False},
            remarks="Returned after project",
        ),
        performed_by="Admin User",
    )

    db.refresh(assigned_asset)
    assert assigned_asset.status == "AVAILABLE"
    assert assigned_asset.condition == "Fair"
    assert ret.condition == "Fair"
    assert ret.accessories == {"charger": True, "bag": False}
    assert ret.remarks == "Returned after project"

    asn = (
        db.query(AssetAssignment)
        .filter(AssetAssignment.asset_id == assigned_asset.id)
        .one()
    )
    assert asn.returned_date == date(2025, 6, 1)

    history = (
        db.query(AssetHistory)
        .filter(AssetHistory.asset_id == assigned_asset.id, AssetHistory.action == "RETURNED")
        .all()
    )
    assert len(history) == 1
    assert history[0].from_employee_id is not None


@pytest.mark.unit
def test_cannot_return_asset_that_is_not_assigned(db: Session, available_asset: Asset):
    with pytest.raises(HTTPException) as exc:
        return_asset(
            db,
            ReturnRequest(asset_id=available_asset.id, return_date=date(2025, 6, 1)),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "No active assignment" in exc.value.detail


@pytest.mark.unit
def test_cannot_return_invalid_asset(db: Session):
    with pytest.raises(HTTPException) as exc:
        return_asset(
            db,
            ReturnRequest(asset_id=99999, return_date=date(2025, 6, 1)),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 404


@pytest.mark.unit
def test_cannot_return_dumped_asset(db: Session, dumped_asset: Asset):
    with pytest.raises(HTTPException) as exc:
        return_asset(
            db,
            ReturnRequest(asset_id=dumped_asset.id, return_date=date(2025, 6, 1)),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "dumped" in exc.value.detail.lower()


@pytest.mark.unit
def test_cannot_create_duplicate_active_return(
    db: Session, assigned_asset: Asset
):
    return_asset(
        db,
        ReturnRequest(asset_id=assigned_asset.id, return_date=date(2025, 6, 1)),
        performed_by="Admin User",
    )
    with pytest.raises(HTTPException) as exc:
        return_asset(
            db,
            ReturnRequest(asset_id=assigned_asset.id, return_date=date(2025, 6, 2)),
            performed_by="Admin User",
        )
    assert exc.value.status_code == 400
    assert "No active assignment" in exc.value.detail


@pytest.mark.unit
def test_return_creates_return_record(db: Session, assigned_asset: Asset):
    return_asset(
        db,
        ReturnRequest(
            asset_id=assigned_asset.id,
            return_date=date(2025, 6, 5),
            accessories={"mouse": True},
        ),
        performed_by="Admin User",
    )
    rows = db.query(AssetReturn).filter(AssetReturn.asset_id == assigned_asset.id).all()
    assert len(rows) == 1
    assert rows[0].accessories == {"mouse": True}
