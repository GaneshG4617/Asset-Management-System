from fastapi import APIRouter, Depends
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import require_read
from app.models.asset import Asset, AssetHistory, AssetType
from app.models.user import User
from app.schemas.dashboard import DashboardOut, RecentActivity, StatusCount, TypeCount
from app.services.labels import format_asset_type_name

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

FEATURED_TYPES = ("LAPTOP", "DESKTOP")


@router.get("", response_model=DashboardOut)
def get_dashboard(db: Session = Depends(get_db), _: User = Depends(require_read("dashboard"))):
    total = db.query(func.count(Asset.id)).scalar() or 0

    status_rows = db.query(Asset.status, func.count(Asset.id)).group_by(Asset.status).all()
    by_status = [StatusCount(status=s, count=c) for s, c in status_rows]

    type_rows = (
        db.query(AssetType.code, AssetType.name, func.count(Asset.id))
        .outerjoin(Asset, Asset.asset_type_id == AssetType.id)
        .filter(AssetType.is_active.is_(True))
        .group_by(AssetType.id)
        .order_by(
            case((AssetType.code.in_(FEATURED_TYPES), 0), else_=1),
            func.lower(AssetType.name),
        )
        .all()
    )
    by_type = [
        TypeCount(type_code=code, type_name=format_asset_type_name(name), count=c)
        for code, name, c in type_rows
    ]

    recent = (
        db.query(AssetHistory)
        .options(joinedload(AssetHistory.asset))
        .order_by(AssetHistory.created_at.desc())
        .limit(15)
        .all()
    )
    activity = [
        RecentActivity(
            id=h.id,
            asset_id=h.asset_id,
            asset_code=h.asset.asset_code,
            brand=h.asset.brand,
            model=h.asset.model,
            action=h.action,
            description=h.description,
            timestamp=h.created_at,
        )
        for h in recent
    ]

    return DashboardOut(
        total_assets=total,
        by_status=by_status,
        by_type=by_type,
        recent_activity=activity,
    )
