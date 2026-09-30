"""Repair totals derived from existing repair records."""

from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.asset import AssetRepair


COMPLETED_REPAIR_STATUS = "Completed"


def summarize_repairs(
    db: Session,
    asset_id: int,
    *,
    status: str | None = None,
) -> tuple[int, Decimal | None]:
    """Return (count, total_cost) for an asset.

    Count is the number of matching repair rows. Cost is the sum of recorded costs.
    No repairs yields (0, 0). Repairs with no recorded costs yield (count, None)
    so callers do not present an unknown total as zero.

    Pass status to limit the total, for example completed repairs only.
    The default still includes every repair row so existing callers stay unchanged.
    """
    query = db.query(
        func.count(AssetRepair.id),
        func.sum(AssetRepair.repair_cost),
        func.count(AssetRepair.repair_cost),
    ).filter(AssetRepair.asset_id == asset_id)
    if status is not None:
        query = query.filter(AssetRepair.status == status)
    count, total, known = query.one()
    repair_count = int(count or 0)
    known_costs = int(known or 0)
    if repair_count == 0:
        return 0, Decimal("0.00")
    if known_costs == 0 or total is None:
        return repair_count, None
    return repair_count, total
