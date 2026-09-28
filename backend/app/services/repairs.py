"""Repair totals derived from existing repair records."""

from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.asset import AssetRepair


def summarize_repairs(db: Session, asset_id: int) -> tuple[int, Decimal | None]:
    """Return (count, total_cost) for an asset.

    Count is the number of repair rows. Cost is the sum of recorded costs.
    No repairs yields (0, 0). Repairs with no recorded costs yield (count, None)
    so callers do not present an unknown total as zero.
    """
    count, total, known = (
        db.query(
            func.count(AssetRepair.id),
            func.sum(AssetRepair.repair_cost),
            func.count(AssetRepair.repair_cost),
        )
        .filter(AssetRepair.asset_id == asset_id)
        .one()
    )
    repair_count = int(count or 0)
    known_costs = int(known or 0)
    if repair_count == 0:
        return 0, Decimal("0.00")
    if known_costs == 0 or total is None:
        return repair_count, None
    return repair_count, total
