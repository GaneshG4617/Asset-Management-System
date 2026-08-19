from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import require_read, require_write
from app.models.asset import Asset, AssetAssignment, AssetRepair, AssetReturn
from app.models.user import User
from app.schemas.asset import (
    AssignRequest,
    AssignmentOut,
    DumpRequest,
    ReassignRequest,
    RepairComplete,
    RepairCreate,
    RepairOut,
    ReturnOut,
    ReturnRequest,
)
from app.services import lifecycle as lifecycle_service
from app.services.labels import format_asset_type_name

router = APIRouter(prefix="/api", tags=["lifecycle"])


def _assignment_out(asn: AssetAssignment) -> AssignmentOut:
    return AssignmentOut(
        id=asn.id,
        assignment_code=asn.assignment_code,
        asset_id=asn.asset_id,
        asset_code=asn.asset.asset_code,
        asset_type_name=format_asset_type_name(asn.asset.asset_type.name) if asn.asset.asset_type else None,
        brand=asn.asset.brand,
        model=asn.asset.model,
        employee_id=asn.employee_id,
        employee_code=asn.employee.employee_code,
        employee_name=asn.employee.name,
        assigned_date=asn.assigned_date,
        returned_date=asn.returned_date,
        assigned_by=asn.assigned_by,
        condition=asn.condition,
        remarks=asn.remarks,
        is_current=asn.returned_date is None,
    )


@router.get("/assignments", response_model=list[AssignmentOut])
def list_assignments(
    current_only: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require_read("assignments")),
):
    query = db.query(AssetAssignment).options(
        joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
        joinedload(AssetAssignment.employee),
    )
    if current_only:
        query = query.filter(AssetAssignment.returned_date.is_(None))
    rows = query.order_by(AssetAssignment.assigned_date.desc()).all()
    return [_assignment_out(r) for r in rows]


@router.post("/assignments", response_model=AssignmentOut, status_code=201)
def assign(
    body: AssignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_write("assignments")),
):
    asn = lifecycle_service.assign_asset(db, body, current_user.full_name)
    asn = (
        db.query(AssetAssignment)
        .options(
            joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
            joinedload(AssetAssignment.employee),
        )
        .filter(AssetAssignment.id == asn.id)
        .first()
    )
    return _assignment_out(asn)


@router.post("/returns", response_model=ReturnOut, status_code=201)
def return_asset(
    body: ReturnRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_write("returns")),
):
    ret = lifecycle_service.return_asset(db, body, current_user.full_name)
    ret = (
        db.query(AssetReturn)
        .options(joinedload(AssetReturn.asset), joinedload(AssetReturn.employee))
        .filter(AssetReturn.id == ret.id)
        .first()
    )
    return ReturnOut(
        id=ret.id,
        asset_id=ret.asset_id,
        asset_code=ret.asset.asset_code,
        employee_id=ret.employee_id,
        employee_name=ret.employee.name,
        return_date=ret.return_date,
        condition=ret.condition,
        accessories=ret.accessories,
        remarks=ret.remarks,
    )


@router.get("/returns", response_model=list[ReturnOut])
def list_returns(db: Session = Depends(get_db), _: User = Depends(require_read("returns"))):
    rows = (
        db.query(AssetReturn)
        .options(joinedload(AssetReturn.asset), joinedload(AssetReturn.employee))
        .order_by(AssetReturn.return_date.desc())
        .all()
    )
    return [
        ReturnOut(
            id=r.id,
            asset_id=r.asset_id,
            asset_code=r.asset.asset_code,
            employee_id=r.employee_id,
            employee_name=r.employee.name,
            return_date=r.return_date,
            condition=r.condition,
            accessories=r.accessories,
            remarks=r.remarks,
        )
        for r in rows
    ]


@router.post("/reassign", response_model=AssignmentOut, status_code=201)
def reassign(
    body: ReassignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_write("assignments")),
):
    asn = lifecycle_service.reassign_asset(db, body, current_user.full_name)
    asn = (
        db.query(AssetAssignment)
        .options(
            joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
            joinedload(AssetAssignment.employee),
        )
        .filter(AssetAssignment.id == asn.id)
        .first()
    )
    return _assignment_out(asn)


@router.get("/repairs", response_model=list[RepairOut])
def list_repairs(db: Session = Depends(get_db), _: User = Depends(require_read("repairs"))):
    rows = (
        db.query(AssetRepair)
        .options(joinedload(AssetRepair.asset))
        .order_by(AssetRepair.repair_date.desc())
        .all()
    )
    return [
        RepairOut(
            id=r.id,
            asset_id=r.asset_id,
            asset_code=r.asset.asset_code,
            brand=r.asset.brand,
            model=r.asset.model,
            repair_date=r.repair_date,
            problem=r.problem,
            repair_vendor=r.repair_vendor,
            repair_cost=r.repair_cost,
            returned_date=r.returned_date,
            status=r.status,
            remarks=r.remarks,
        )
        for r in rows
    ]


@router.post("/repairs", response_model=RepairOut, status_code=201)
def create_repair(
    body: RepairCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_write("repairs")),
):
    repair = lifecycle_service.start_repair(db, body, current_user.full_name)
    repair = (
        db.query(AssetRepair)
        .options(joinedload(AssetRepair.asset))
        .filter(AssetRepair.id == repair.id)
        .first()
    )
    return RepairOut(
        id=repair.id,
        asset_id=repair.asset_id,
        asset_code=repair.asset.asset_code,
        brand=repair.asset.brand,
        model=repair.asset.model,
        repair_date=repair.repair_date,
        problem=repair.problem,
        repair_vendor=repair.repair_vendor,
        repair_cost=repair.repair_cost,
        returned_date=repair.returned_date,
        status=repair.status,
        remarks=repair.remarks,
    )


@router.post("/repairs/{repair_id}/complete", response_model=RepairOut)
def complete_repair(
    repair_id: int,
    body: RepairComplete,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_write("repairs")),
):
    repair = lifecycle_service.complete_repair(db, repair_id, body, current_user.full_name)
    repair = (
        db.query(AssetRepair)
        .options(joinedload(AssetRepair.asset))
        .filter(AssetRepair.id == repair.id)
        .first()
    )
    return RepairOut(
        id=repair.id,
        asset_id=repair.asset_id,
        asset_code=repair.asset.asset_code,
        brand=repair.asset.brand,
        model=repair.asset.model,
        repair_date=repair.repair_date,
        problem=repair.problem,
        repair_vendor=repair.repair_vendor,
        repair_cost=repair.repair_cost,
        returned_date=repair.returned_date,
        status=repair.status,
        remarks=repair.remarks,
    )


@router.post("/dump")
def dump_asset(
    body: DumpRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_write("assets")),
):
    asset = lifecycle_service.dump_asset(db, body, current_user.full_name)
    return {"id": asset.id, "asset_code": asset.asset_code, "status": asset.status}
