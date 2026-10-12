import re

from sqlalchemy import Integer, cast, func
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetType
from app.models.employee import Employee
from app.models.vendor import Vendor
from app.services.labels import is_other_asset_type


def _highest_number(db: Session, column, prefix: str) -> int:
    """Largest trailing number among codes that start with prefix.

    Count-based codes collide once a row is deleted, so the next code always
    follows the highest one in use. PostgreSQL substring(text, pattern) returns
    the regex match.
    """
    trailing_number = cast(func.substring(column, r"([0-9]+)$"), Integer)
    return db.query(func.max(trailing_number)).filter(column.like(f"{prefix}%")).scalar() or 0


def next_employee_code(db: Session) -> str:
    return f"EMP{_highest_number(db, Employee.employee_code, 'EMP') + 1:05d}"


def next_vendor_code(db: Session) -> str:
    return f"VEN-{_highest_number(db, Vendor.vendor_code, 'VEN-') + 1:03d}"


def next_asset_code(db: Session, asset_type: AssetType) -> str:
    prefix = f"AST-{asset_type.code}-"
    latest = (
        db.query(Asset)
        .filter(Asset.asset_code.like(f"{prefix}%"))
        .order_by(Asset.id.desc())
        .first()
    )
    if latest and latest.asset_code.startswith(prefix):
        try:
            num = int(latest.asset_code.split("-")[-1]) + 1
        except ValueError:
            num = 1
    else:
        num = 1
    return f"{prefix}{num:05d}"


def next_assignment_code(db: Session) -> str:
    """Next ASN-##### from the highest existing code, not the row count.

    Count-based codes collide after assignment rows are deleted.
    """
    return f"ASN-{_highest_number(db, AssetAssignment.assignment_code, '') + 1:05d}"


def code_from_type_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", name).upper()
    if len(cleaned) < 2:
        cleaned = (cleaned + "XX")[:2]
    return cleaned[:10]


def resolve_or_create_asset_type(db: Session, name: str) -> AssetType:
    cleaned_name = " ".join(name.split()).strip()
    if not cleaned_name:
        raise ValueError("Custom asset type name is required")

    existing = (
        db.query(AssetType)
        .filter(func.lower(AssetType.name) == cleaned_name.lower())
        .first()
    )
    if existing:
        if is_other_asset_type(code=existing.code, name=existing.name):
            raise ValueError("Please enter a specific asset type name")
        existing.is_active = True
        return existing

    base = code_from_type_name(cleaned_name)
    if is_other_asset_type(code=base):
        base = "CUSTOM"
    code = base
    suffix = 1
    while db.query(AssetType).filter(AssetType.code == code).first():
        tail = str(suffix)
        code = f"{base[: 10 - len(tail)]}{tail}"
        suffix += 1

    asset_type = AssetType(code=code, name=cleaned_name, is_active=True)
    db.add(asset_type)
    db.flush()
    return asset_type
