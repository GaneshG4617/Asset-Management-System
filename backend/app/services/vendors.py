from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.asset import Asset
from app.models.vendor import Vendor


def vendor_supplied_counts(db: Session) -> dict[int, int]:
    rows = (
        db.query(Asset.vendor_id, func.count(Asset.id))
        .filter(Asset.vendor_id.isnot(None))
        .group_by(Asset.vendor_id)
        .all()
    )
    return {int(vendor_id): int(count) for vendor_id, count in rows}


def vendor_has_supplied_assets(db: Session, vendor_id: int) -> bool:
    return db.query(Asset.id).filter(Asset.vendor_id == vendor_id).first() is not None


def require_purchasable_vendor(
    db: Session,
    vendor_id: int | None,
    *,
    current_vendor_id: int | None = None,
) -> Vendor | None:
    if not vendor_id:
        return None
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=400, detail="Invalid vendor")
    if (vendor.status or "").strip().lower() != "active" and vendor.id != current_vendor_id:
        raise HTTPException(status_code=400, detail="Select an Active vendor.")
    return vendor
