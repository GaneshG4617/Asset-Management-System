from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetRepair, AssetReturn
from app.models.employee import Employee
from app.schemas.asset import (
    AssignRequest,
    DumpRequest,
    ReassignRequest,
    RepairComplete,
    RepairCreate,
    ReturnRequest,
)
from app.services.codes import next_assignment_code
from app.services.history import append_history


def _get_asset(db: Session, asset_id: int) -> Asset:
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


def _current_assignment(db: Session, asset_id: int) -> AssetAssignment | None:
    return (
        db.query(AssetAssignment)
        .filter(AssetAssignment.asset_id == asset_id, AssetAssignment.returned_date.is_(None))
        .first()
    )


def assign_asset(db: Session, body: AssignRequest, performed_by: str) -> AssetAssignment:
    asset = _get_asset(db, body.asset_id)
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot assign a dumped asset")
    if asset.status != "AVAILABLE":
        raise HTTPException(status_code=400, detail=f"Asset must be AVAILABLE (current: {asset.status})")
    if _current_assignment(db, asset.id):
        raise HTTPException(status_code=400, detail="Asset already has an active assignment")

    employee = db.query(Employee).filter(Employee.id == body.employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    if employee.status != "Active":
        raise HTTPException(status_code=400, detail="Employee is not active")

    asn = AssetAssignment(
        assignment_code=next_assignment_code(db),
        asset_id=asset.id,
        employee_id=employee.id,
        assigned_date=body.assigned_date,
        assigned_by=performed_by,
        condition=body.condition,
        remarks=body.remarks,
    )
    asset.status = "ASSIGNED"
    if body.condition:
        asset.condition = body.condition
    db.add(asn)
    append_history(
        db,
        asset_id=asset.id,
        action="ASSIGNED",
        description=f"Assigned to {employee.name} ({employee.employee_code})",
        performed_by=performed_by,
        to_employee_id=employee.id,
        event_date=body.assigned_date,
    )
    db.commit()
    db.refresh(asn)
    return asn


def return_asset(db: Session, body: ReturnRequest, performed_by: str) -> AssetReturn:
    asset = _get_asset(db, body.asset_id)
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot return a dumped asset")
    asn = _current_assignment(db, asset.id)
    if not asn:
        raise HTTPException(status_code=400, detail="No active assignment to return")

    employee = db.query(Employee).filter(Employee.id == asn.employee_id).first()
    asn.returned_date = body.return_date
    asset.status = "AVAILABLE"
    if body.condition:
        asset.condition = body.condition

    ret = AssetReturn(
        asset_id=asset.id,
        employee_id=asn.employee_id,
        assignment_id=asn.id,
        return_date=body.return_date,
        condition=body.condition,
        accessories=body.accessories,
        remarks=body.remarks,
    )
    db.add(ret)
    append_history(
        db,
        asset_id=asset.id,
        action="RETURNED",
        description=f"Returned by {employee.name if employee else 'employee'}",
        performed_by=performed_by,
        from_employee_id=asn.employee_id,
        event_date=body.return_date,
        metadata={"accessories": body.accessories} if body.accessories else None,
    )
    db.commit()
    db.refresh(ret)
    return ret


def reassign_asset(db: Session, body: ReassignRequest, performed_by: str) -> AssetAssignment:
    asset = _get_asset(db, body.asset_id)
    if asset.status != "ASSIGNED":
        raise HTTPException(status_code=400, detail="Asset must be ASSIGNED to reassign")
    asn = _current_assignment(db, asset.id)
    if not asn:
        raise HTTPException(status_code=400, detail="No active assignment found")

    old_employee = db.query(Employee).filter(Employee.id == asn.employee_id).first()
    new_employee = db.query(Employee).filter(Employee.id == body.new_employee_id).first()
    if not new_employee:
        raise HTTPException(status_code=404, detail="New employee not found")
    if new_employee.status != "Active":
        raise HTTPException(status_code=400, detail="New employee is not active")
    if new_employee.id == asn.employee_id:
        raise HTTPException(status_code=400, detail="New employee is the same as current")

    asn.returned_date = body.reassignment_date
    new_asn = AssetAssignment(
        assignment_code=next_assignment_code(db),
        asset_id=asset.id,
        employee_id=new_employee.id,
        assigned_date=body.reassignment_date,
        assigned_by=performed_by,
        condition=body.condition or asn.condition,
        remarks=body.reason,
    )
    asset.status = "ASSIGNED"
    db.add(new_asn)
    reason = f" Reason: {body.reason}" if body.reason else ""
    append_history(
        db,
        asset_id=asset.id,
        action="REASSIGNED",
        description=(
            f"Reassigned from {old_employee.name if old_employee else 'previous'} "
            f"to {new_employee.name} ({new_employee.employee_code}).{reason}"
        ),
        performed_by=performed_by,
        from_employee_id=asn.employee_id,
        to_employee_id=new_employee.id,
        event_date=body.reassignment_date,
    )
    db.commit()
    db.refresh(new_asn)
    return new_asn


def start_repair(db: Session, body: RepairCreate, performed_by: str) -> AssetRepair:
    asset = _get_asset(db, body.asset_id)
    if asset.status in ("DUMPED", "UNDER_REPAIR"):
        raise HTTPException(status_code=400, detail=f"Cannot send asset for repair (status: {asset.status})")

    previous_status = asset.status
    repair = AssetRepair(
        asset_id=asset.id,
        repair_date=body.repair_date,
        problem=body.problem,
        repair_vendor=body.repair_vendor,
        repair_cost=body.repair_cost,
        status="In Progress",
        previous_status=previous_status,
        remarks=body.remarks,
    )
    asset.status = "UNDER_REPAIR"
    db.add(repair)
    append_history(
        db,
        asset_id=asset.id,
        action="SENT_FOR_REPAIR",
        description=f"Sent for repair: {body.problem} (was {previous_status})",
        performed_by=performed_by,
        event_date=body.repair_date,
        metadata={"previous_status": previous_status},
    )
    db.commit()
    db.refresh(repair)
    return repair


def complete_repair(db: Session, repair_id: int, body: RepairComplete, performed_by: str) -> AssetRepair:
    repair = db.query(AssetRepair).filter(AssetRepair.id == repair_id).first()
    if not repair:
        raise HTTPException(status_code=404, detail="Repair not found")
    if repair.status == "Completed":
        raise HTTPException(status_code=400, detail="Repair already completed")

    asset = _get_asset(db, repair.asset_id)
    repair.returned_date = body.returned_date
    repair.status = body.status
    if body.repair_cost is not None:
        repair.repair_cost = body.repair_cost
    if body.remarks:
        repair.remarks = body.remarks

    asn = _current_assignment(db, asset.id)
    if body.restore_to_employee and asn:
        asset.status = "ASSIGNED"
        dest = "ASSIGNED"
    else:
        if asn:
            asn.returned_date = body.returned_date
        asset.status = "AVAILABLE"
        dest = "AVAILABLE"

    append_history(
        db,
        asset_id=asset.id,
        action="RECEIVED_FROM_REPAIR",
        description=f"Received from repair. Status set to {dest}",
        performed_by=performed_by,
        event_date=body.returned_date,
    )
    db.commit()
    db.refresh(repair)
    return repair


def dump_asset(db: Session, body: DumpRequest, performed_by: str) -> Asset:
    asset = _get_asset(db, body.asset_id)
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Asset is already dumped")

    asn = _current_assignment(db, asset.id)
    if asn:
        asn.returned_date = body.dump_date

    asset.status = "DUMPED"
    asset.dumped_at = body.dump_date
    asset.dump_reason = body.reason
    if body.condition:
        asset.condition = body.condition
    if body.remarks:
        asset.notes = ((asset.notes + "\n") if asset.notes else "") + body.remarks

    append_history(
        db,
        asset_id=asset.id,
        action="DUMPED",
        description=f"Asset dumped. Reason: {body.reason}"
        + (f". {body.remarks}" if body.remarks else ""),
        performed_by=performed_by,
        from_employee_id=asn.employee_id if asn else None,
        event_date=body.dump_date,
        metadata={"reason": body.reason, "condition": body.condition},
    )
    db.commit()
    db.refresh(asset)
    return asset
