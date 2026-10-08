from datetime import date

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetRepair, AssetReturn
from app.models.employee import Employee
from app.schemas.asset import (
    AssignRequest,
    DumpRequest,
    FoundRequest,
    LostRequest,
    ReassignRequest,
    RepairComplete,
    RepairCreate,
    RepairUpdate,
    ReturnRequest,
    UpdateMembersRequest,
)
from app.services.assignment_support import (
    assignment_source_label,
    attach_members,
    departments_match,
    normalize_department,
    validate_team_members,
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


def _employee_target(db: Session, employee_id: int | None) -> Employee:
    if not employee_id:
        raise HTTPException(status_code=400, detail="employee_id is required")
    employee = db.query(Employee).filter(Employee.id == employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    if employee.status != "Active":
        raise HTTPException(status_code=400, detail="Employee is not active")
    return employee


def _build_assignment(
    db: Session,
    *,
    asset: Asset,
    kind: str,
    employee_id: int | None,
    team_department: str | None,
    member_ids: list[int],
    assigned_date: date,
    performed_by: str,
    condition: str | None,
    remarks: str | None,
) -> tuple[AssetAssignment, str, dict | None, int | None]:
    if kind == "team":
        members = validate_team_members(db, team_department or "", member_ids)
        asn = AssetAssignment(
            assignment_code=next_assignment_code(db),
            asset_id=asset.id,
            assignment_kind="team",
            employee_id=None,
            team_department=normalize_department(members[0].department),
            assigned_date=assigned_date,
            assigned_by=performed_by,
            condition=condition,
            remarks=remarks,
        )
        attach_members(db, asn, members)
        description = f"Assigned to team {asn.team_department} ({len(members)} members)"
        metadata = {"team_department": asn.team_department, "member_ids": [m.id for m in members]}
        return asn, description, metadata, None

    employee = _employee_target(db, employee_id)
    asn = AssetAssignment(
        assignment_code=next_assignment_code(db),
        asset_id=asset.id,
        assignment_kind="employee",
        employee_id=employee.id,
        team_department=None,
        assigned_date=assigned_date,
        assigned_by=performed_by,
        condition=condition,
        remarks=remarks,
    )
    description = f"Assigned to {employee.name} ({employee.employee_code})"
    return asn, description, None, employee.id


def assign_asset(db: Session, body: AssignRequest, performed_by: str) -> AssetAssignment:
    asset = _get_asset(db, body.asset_id)
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot assign a dumped asset")
    if asset.status != "AVAILABLE":
        raise HTTPException(status_code=400, detail=f"Asset must be AVAILABLE (current: {asset.status})")
    if _current_assignment(db, asset.id):
        raise HTTPException(status_code=400, detail="Asset already has an active assignment")

    asn, description, metadata, to_employee_id = _build_assignment(
        db,
        asset=asset,
        kind=body.kind,
        employee_id=body.employee_id,
        team_department=body.team_department,
        member_ids=body.member_ids,
        assigned_date=body.assigned_date,
        performed_by=performed_by,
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
        description=description,
        performed_by=performed_by,
        to_employee_id=to_employee_id,
        event_date=body.assigned_date,
        metadata=metadata,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Could not create this assignment. Please try again.",
        ) from exc
    db.refresh(asn)
    return asn


def return_asset(db: Session, body: ReturnRequest, performed_by: str) -> AssetReturn:
    asset = _get_asset(db, body.asset_id)
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot return a dumped asset")
    asn = _current_assignment(db, asset.id)
    if not asn:
        raise HTTPException(status_code=400, detail="No active assignment to return")

    employee = db.query(Employee).filter(Employee.id == asn.employee_id).first() if asn.employee_id else None
    asn.returned_date = body.return_date
    asset.status = "AVAILABLE"
    if body.condition:
        asset.condition = body.condition

    if asn.assignment_kind == "team" and asn.team_department:
        description = f"Returned by team {asn.team_department}"
        metadata: dict | None = {"team_department": asn.team_department}
        if body.accessories:
            metadata["accessories"] = body.accessories
    else:
        description = f"Returned by {employee.name if employee else 'employee'}"
        metadata = {"accessories": body.accessories} if body.accessories else None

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
        description=description,
        performed_by=performed_by,
        from_employee_id=asn.employee_id,
        event_date=body.return_date,
        metadata=metadata,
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

    if body.kind == "employee":
        if body.new_employee_id == asn.employee_id and asn.assignment_kind == "employee":
            raise HTTPException(status_code=400, detail="New employee is the same as current")
    else:
        current_ids = sorted(m.employee_id for m in asn.members)
        next_ids = sorted(set(body.member_ids))
        if (
            asn.assignment_kind == "team"
            and departments_match(asn.team_department, body.team_department)
            and current_ids == next_ids
        ):
            raise HTTPException(status_code=400, detail="Asset is already assigned to this team")

    old_label = assignment_source_label(asn)
    asn.returned_date = body.reassignment_date
    new_asn, assigned_description, metadata, to_employee_id = _build_assignment(
        db,
        asset=asset,
        kind=body.kind,
        employee_id=body.new_employee_id,
        team_department=body.team_department,
        member_ids=body.member_ids,
        assigned_date=body.reassignment_date,
        performed_by=performed_by,
        condition=body.condition or asn.condition,
        remarks=body.reason,
    )
    new_label = assigned_description.replace("Assigned to ", "", 1)
    asset.status = "ASSIGNED"
    db.add(new_asn)
    reason = f" Reason: {body.reason}" if body.reason else ""
    append_history(
        db,
        asset_id=asset.id,
        action="REASSIGNED",
        description=f"Reassigned from {old_label} to {new_label}.{reason}",
        performed_by=performed_by,
        from_employee_id=asn.employee_id,
        to_employee_id=to_employee_id,
        event_date=body.reassignment_date,
        metadata=metadata,
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Could not create this assignment. Please try again.",
        ) from exc
    db.refresh(new_asn)
    return new_asn


def update_assignment_members(
    db: Session, assignment_id: int, body: UpdateMembersRequest, performed_by: str
) -> AssetAssignment:
    asn = (
        db.query(AssetAssignment)
        .filter(AssetAssignment.id == assignment_id, AssetAssignment.returned_date.is_(None))
        .first()
    )
    if not asn:
        raise HTTPException(status_code=404, detail="Current assignment not found")
    if asn.assignment_kind != "team" or not asn.team_department:
        raise HTTPException(status_code=400, detail="Members can only be changed on a team assignment")

    members = validate_team_members(db, asn.team_department, body.member_ids)
    attach_members(db, asn, members)
    append_history(
        db,
        asset_id=asn.asset_id,
        action="UPDATED",
        description=f"Updated team {asn.team_department} members ({len(members)})",
        performed_by=performed_by,
        metadata={"team_department": asn.team_department, "member_ids": [m.id for m in members]},
    )
    db.commit()
    db.refresh(asn)
    return asn


def start_repair(db: Session, body: RepairCreate, performed_by: str) -> AssetRepair:
    asset = _get_asset(db, body.asset_id)
    if asset.status in ("DUMPED", "UNDER_REPAIR", "LOST"):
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


def persist_repair_edit(db: Session, repair_id: int, body: RepairUpdate, performed_by: str) -> AssetRepair:
    repair = db.query(AssetRepair).filter(AssetRepair.id == repair_id).first()
    if not repair:
        raise HTTPException(status_code=404, detail="Repair not found")

    data = body.model_dump(exclude_unset=True)
    if "problem" in data:
        problem = (data["problem"] or "").strip()
        if not problem:
            raise HTTPException(status_code=400, detail="Problem is required")
        data["problem"] = problem
    for key in ("repair_vendor", "remarks"):
        if key in data and isinstance(data[key], str):
            data[key] = data[key].strip() or None

    changed: list[str] = []
    for key in ("repair_date", "problem", "repair_vendor", "repair_cost", "remarks"):
        if key not in data:
            continue
        value = data[key]
        if getattr(repair, key) != value:
            changed.append(key.replace("_", " "))
        setattr(repair, key, value)

    if changed:
        append_history(
            db,
            asset_id=repair.asset_id,
            action="UPDATED",
            description="Updated repair: " + ", ".join(changed),
            performed_by=performed_by,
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

    was_lost = asset.status == "LOST"
    asset.status = "DUMPED"
    asset.dumped_at = body.dump_date
    asset.dump_reason = body.reason
    # A lost asset can be written off. Lost details exist only while status is LOST.
    asset.lost_at = None
    asset.lost_reason = None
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
        metadata={"reason": body.reason, "condition": body.condition, "was_lost": was_lost},
    )
    db.commit()
    db.refresh(asset)
    return asset


def mark_lost(db: Session, body: LostRequest, performed_by: str) -> Asset:
    asset = _get_asset(db, body.asset_id)
    if asset.status == "LOST":
        raise HTTPException(status_code=400, detail="Asset is already marked lost")
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot mark a dumped asset as lost")
    if asset.status == "UNDER_REPAIR":
        raise HTTPException(
            status_code=400,
            detail="Asset is under repair. Complete the open repair first",
        )

    asn = _current_assignment(db, asset.id)
    if asn:
        if body.lost_date < asn.assigned_date:
            raise HTTPException(
                status_code=400,
                detail="Lost date cannot be before the current assignment date",
            )
        asn.returned_date = body.lost_date

    asset.status = "LOST"
    asset.lost_at = body.lost_date
    asset.lost_reason = body.reason
    if body.remarks:
        asset.notes = ((asset.notes + "\n") if asset.notes else "") + body.remarks

    holder = assignment_source_label(asn) if asn else None
    description = f"Marked lost. Reason: {body.reason}"
    if holder:
        description += f". Last with {holder}"
    if body.remarks:
        description += f". {body.remarks}"
    append_history(
        db,
        asset_id=asset.id,
        action="LOST",
        description=description,
        performed_by=performed_by,
        from_employee_id=asn.employee_id if asn else None,
        event_date=body.lost_date,
        metadata={
            "reason": body.reason,
            "assignment_id": asn.id if asn else None,
        },
    )
    db.commit()
    db.refresh(asset)
    return asset


def mark_found(db: Session, body: FoundRequest, performed_by: str) -> Asset:
    asset = _get_asset(db, body.asset_id)
    if asset.status != "LOST":
        raise HTTPException(status_code=400, detail="Only a lost asset can be marked found")
    if asset.lost_at and body.found_date < asset.lost_at:
        raise HTTPException(status_code=400, detail="Found date cannot be before the lost date")

    lost_at, lost_reason = asset.lost_at, asset.lost_reason
    asset.status = "AVAILABLE"
    asset.lost_at = None
    asset.lost_reason = None
    if body.condition:
        asset.condition = body.condition
    if body.remarks:
        asset.notes = ((asset.notes + "\n") if asset.notes else "") + body.remarks

    description = "Marked found. Status set to AVAILABLE"
    if body.condition:
        description += f". Condition: {body.condition}"
    if body.remarks:
        description += f". {body.remarks}"
    append_history(
        db,
        asset_id=asset.id,
        action="FOUND",
        description=description,
        performed_by=performed_by,
        event_date=body.found_date,
        metadata={
            "lost_at": lost_at.isoformat() if lost_at else None,
            "lost_reason": lost_reason,
            "condition": body.condition,
        },
    )
    db.commit()
    db.refresh(asset)
    return asset
