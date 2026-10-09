"""Repair totals derived from existing repair records."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session

from app.models.asset import AssetRepair


COMPLETED_REPAIR_STATUS = "Completed"
IN_PROGRESS_REPAIR_STATUS = "In Progress"
CANCELLED_REPAIR_STATUS = "Cancelled"


@dataclass(frozen=True)
class RepairTotals:
    """Repair figures used by asset health.

    count, cost, uncosted and recent cover completed repairs only. cost is the sum
    of recorded costs, or None when no completed repair has a cost; uncosted is how
    many completed repairs have no cost, so a partial total is never shown as
    complete; recent counts completed repairs sent on or after recent_since.
    open_cost is the recorded cost of repairs still in progress, for display only.
    """

    count: int = 0
    cost: Decimal | None = Decimal("0.00")
    uncosted: int = 0
    recent: int = 0
    open_cost: Decimal | None = None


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
    Cancelled repairs never count: the work did not happen.
    """
    query = db.query(
        func.count(AssetRepair.id),
        func.sum(AssetRepair.repair_cost),
        func.count(AssetRepair.repair_cost),
    ).filter(AssetRepair.asset_id == asset_id, AssetRepair.status != CANCELLED_REPAIR_STATUS)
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


def repair_totals_by_asset(
    db: Session,
    asset_ids: Iterable[int],
    *,
    recent_since: date,
) -> dict[int, RepairTotals]:
    """Repair totals for many assets in one grouped query.

    Every requested asset id is present in the result; assets with no repairs
    get zero totals. Cancelled repairs are ignored.
    """
    ids = sorted(set(asset_ids))
    totals = {asset_id: RepairTotals() for asset_id in ids}
    if not ids:
        return totals

    completed = AssetRepair.status == COMPLETED_REPAIR_STATUS
    in_progress = AssetRepair.status == IN_PROGRESS_REPAIR_STATUS
    rows = (
        db.query(
            AssetRepair.asset_id,
            func.sum(case((completed, 1), else_=0)),
            func.sum(case((completed, AssetRepair.repair_cost), else_=None)),
            func.sum(case((and_(completed, AssetRepair.repair_cost.isnot(None)), 1), else_=0)),
            func.sum(case((and_(completed, AssetRepair.repair_date >= recent_since), 1), else_=0)),
            func.sum(case((in_progress, AssetRepair.repair_cost), else_=None)),
        )
        .filter(
            AssetRepair.asset_id.in_(ids),
            AssetRepair.status.in_((COMPLETED_REPAIR_STATUS, IN_PROGRESS_REPAIR_STATUS)),
        )
        .group_by(AssetRepair.asset_id)
        .all()
    )
    for asset_id, count, cost, known, recent, open_cost in rows:
        repair_count = int(count or 0)
        known_costs = int(known or 0)
        if repair_count == 0:
            totals[asset_id] = RepairTotals(open_cost=open_cost)
            continue
        totals[asset_id] = RepairTotals(
            count=repair_count,
            cost=cost if known_costs > 0 and cost is not None else None,
            uncosted=repair_count - known_costs,
            recent=int(recent or 0),
            open_cost=open_cost,
        )
    return totals
