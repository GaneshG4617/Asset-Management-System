from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.models.asset import Asset, AssetAssignment, AssignmentMember
from app.models.employee import Employee
from app.schemas.asset import AssignmentMemberOut


def normalize_department(value: str | None) -> str:
    return " ".join((value or "").split())


def departments_match(left: str | None, right: str | None) -> bool:
    return normalize_department(left).casefold() == normalize_department(right).casefold()


def team_label(department: str) -> str:
    return f"Team: {department}"


def holder_name(asn: AssetAssignment | None) -> str | None:
    if not asn:
        return None
    if asn.assignment_kind == "team" and asn.team_department:
        return team_label(asn.team_department)
    if asn.employee:
        return asn.employee.name
    return None


def holder_code(asn: AssetAssignment | None) -> str | None:
    if not asn:
        return None
    if asn.assignment_kind == "team":
        return asn.team_department
    if asn.employee:
        return asn.employee.employee_code
    return None


def member_outs(asn: AssetAssignment) -> list[AssignmentMemberOut]:
    rows = []
    for member in sorted(asn.members, key=lambda m: (m.employee.name if m.employee else "", m.id)):
        if not member.employee:
            continue
        rows.append(
            AssignmentMemberOut(
                id=member.employee.id,
                employee_code=member.employee.employee_code,
                name=member.employee.name,
            )
        )
    return rows


def load_assignment(db: Session, assignment_id: int) -> AssetAssignment | None:
    return (
        db.query(AssetAssignment)
        .options(
            joinedload(AssetAssignment.asset).joinedload(Asset.asset_type),
            joinedload(AssetAssignment.employee),
            joinedload(AssetAssignment.members).joinedload(AssignmentMember.employee),
        )
        .filter(AssetAssignment.id == assignment_id)
        .first()
    )


def validate_team_members(db: Session, department: str, member_ids: list[int]) -> list[Employee]:
    dept = normalize_department(department)
    if not dept:
        raise HTTPException(status_code=400, detail="Team department is required")
    ids = list(dict.fromkeys(member_ids))
    if not ids:
        raise HTTPException(status_code=400, detail="Select at least one team member")

    active = db.query(Employee).filter(Employee.status == "Active").all()
    if not any(departments_match(emp.department, dept) for emp in active):
        raise HTTPException(status_code=400, detail=f"No active employees in department {dept}")

    employees = db.query(Employee).filter(Employee.id.in_(ids)).all()
    by_id = {emp.id: emp for emp in employees}
    missing = [mid for mid in ids if mid not in by_id]
    if missing:
        raise HTTPException(status_code=400, detail="One or more team members were not found")

    cleaned: list[Employee] = []
    for mid in ids:
        emp = by_id[mid]
        if emp.status != "Active":
            raise HTTPException(status_code=400, detail=f"{emp.name} is not active")
        if not departments_match(emp.department, dept):
            raise HTTPException(
                status_code=400,
                detail=f"{emp.name} is not in department {dept}",
            )
        cleaned.append(emp)
    return cleaned


def attach_members(db: Session, asn: AssetAssignment, employees: list[Employee]) -> None:
    asn.members.clear()
    if asn.id is not None:
        db.flush()
    for emp in employees:
        asn.members.append(AssignmentMember(employee_id=emp.id))


def assignment_source_label(asn: AssetAssignment) -> str:
    if asn.assignment_kind == "team" and asn.team_department:
        return team_label(asn.team_department)
    if asn.employee:
        return f"{asn.employee.name} ({asn.employee.employee_code})"
    return "previous holder"
