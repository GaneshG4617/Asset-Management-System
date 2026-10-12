from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.asset import AssetAssignment, AssetHistory, AssetReturn, AssignmentMember


def employee_has_open_assignments(db: Session, employee_id: int) -> bool:
    personal = (
        db.query(AssetAssignment.id)
        .filter(
            AssetAssignment.employee_id == employee_id,
            AssetAssignment.returned_date.is_(None),
        )
        .first()
    )
    if personal:
        return True
    team = (
        db.query(AssignmentMember.id)
        .join(AssetAssignment, AssetAssignment.id == AssignmentMember.assignment_id)
        .filter(
            AssignmentMember.employee_id == employee_id,
            AssetAssignment.returned_date.is_(None),
            AssetAssignment.assignment_kind == "team",
        )
        .first()
    )
    return team is not None


def employee_has_asset_history(db: Session, employee_id: int) -> bool:
    """True when the employee ever held an asset, alone or in a team, or appears in history."""
    checks = (
        db.query(AssetAssignment.id).filter(AssetAssignment.employee_id == employee_id),
        db.query(AssignmentMember.id).filter(AssignmentMember.employee_id == employee_id),
        db.query(AssetReturn.id).filter(AssetReturn.employee_id == employee_id),
        db.query(AssetHistory.id).filter(
            or_(AssetHistory.from_employee_id == employee_id, AssetHistory.to_employee_id == employee_id)
        ),
    )
    return any(query.first() is not None for query in checks)
