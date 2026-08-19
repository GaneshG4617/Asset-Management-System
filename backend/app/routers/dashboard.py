from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import require_read
from app.models.asset import Asset, AssetHistory, AssetType
from app.models.user import User
from app.schemas.dashboard import DashboardOut, RecentActivity, StatusCount, TypeCount
from app.services.labels import format_asset_type_name, is_other_asset_type

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def get_dashboard(db: Session = Depends(get_db), _: User = Depends(require_read("dashboard"))):
    total = db.query(func.count(Asset.id)).scalar() or 0

    status_rows = db.query(Asset.status, func.count(Asset.id)).group_by(Asset.status).all()
    by_status = [StatusCount(status=s, count=c) for s, c in status_rows]

    type_count = func.count(Asset.id)
    type_rows = (
        db.query(AssetType.id, AssetType.code, AssetType.name, type_count)
        .outerjoin(Asset, Asset.asset_type_id == AssetType.id)
        .filter(AssetType.is_active.is_(True))
        .group_by(AssetType.id)
        .order_by(type_count.desc(), func.lower(AssetType.name))
        .all()
    )
    status_breakdown: dict[int, dict[str, int]] = {}
    for type_id, status, status_count in (
        db.query(Asset.asset_type_id, Asset.status, func.count(Asset.id))
        .group_by(Asset.asset_type_id, Asset.status)
        .all()
    ):
        status_breakdown.setdefault(type_id, {})[status] = status_count

    by_type = []
    for type_id, code, name, total_for_type in type_rows:
        if is_other_asset_type(code=code, name=name):
            continue
        parts = status_breakdown.get(type_id, {})
        by_type.append(
            TypeCount(
                type_code=code,
                type_name=format_asset_type_name(name),
                count=total_for_type,
                available=parts.get("AVAILABLE", 0),
                assigned=parts.get("ASSIGNED", 0),
                under_repair=parts.get("UNDER_REPAIR", 0),
                dumped=parts.get("DUMPED", 0),
                lost=parts.get("LOST", 0),
            )
        )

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
