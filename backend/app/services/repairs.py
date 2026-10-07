"""Repair totals derived from existing repair records."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models.asset import AssetRepair


COMPLETED_REPAIR_STATUS = "Completed"


@dataclass(frozen=True)
class CompletedRepairTotals:
    """Completed-repair figures used by asset health.

    cost is the sum of recorded costs, or None when no completed repair has a cost.
    uncosted is how many completed repairs have no recorded cost, so a partial
    total is never shown as complete. recent counts repairs sent on or after
    the recent_since date.
    """

    count: int
    cost: Decimal | None
    uncosted: int
    recent: int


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


def summarize_completed_repairs(
    db: Session,
    asset_id: int,
    *,
    recent_since: date,
) -> CompletedRepairTotals:
    """Completed-repair count, cost, missing-cost count and recent count in one query."""
    count, total, known, recent = (
        db.query(
            func.count(AssetRepair.id),
            func.sum(AssetRepair.repair_cost),
            func.count(AssetRepair.repair_cost),
            func.sum(case((AssetRepair.repair_date >= recent_since, 1), else_=0)),
        )
        .filter(
            AssetRepair.asset_id == asset_id,
            AssetRepair.status == COMPLETED_REPAIR_STATUS,
        )
        .one()
    )
    repair_count = int(count or 0)
    known_costs = int(known or 0)
    if repair_count == 0:
        return CompletedRepairTotals(count=0, cost=Decimal("0.00"), uncosted=0, recent=0)
    return CompletedRepairTotals(
        count=repair_count,
        cost=total if known_costs > 0 and total is not None else None,
        uncosted=repair_count - known_costs,
        recent=int(recent or 0),
    )
