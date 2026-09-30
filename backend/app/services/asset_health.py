"""Rule-based asset health from condition, open repair, and completed repairs.

Warranty coverage is reported beside the result and does not change the level.
Asset types do not store a useful life, so age is not scored. Health is
calculated on read and is not written back to the asset.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from app.models.asset import Asset
from app.schemas.asset import AssetHealthIndicatorOut, AssetHealthOut
from app.services.repairs import COMPLETED_REPAIR_STATUS, summarize_repairs
from app.services.warranty import warranty_days_remaining, warranty_status

# Thresholds live here so later calibration changes one place.
# The 30-day warranty window stays in app.services.warranty.EXPIRING_SOON_DAYS
# and is informational only. It does not change the health level.
ATTENTION_REPAIR_COUNT = 3
CRITICAL_REPAIR_COUNT = 5
ATTENTION_COST_RATIO = Decimal("0.25")
CRITICAL_COST_RATIO = Decimal("0.50")
UNDER_REPAIR_STATUS = "UNDER_REPAIR"

_SUMMARIES = {
    "HEALTHY": "No significant health issues detected.",
    "ATTENTION": "This asset has conditions that should be reviewed.",
    "CRITICAL": "This asset has a significant health problem.",
}


def _cost_message(repair_cost: Decimal, purchase_cost: Decimal) -> str:
    percent = (repair_cost / purchase_cost) * Decimal(100)
    shown = percent.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    text = format(shown, "f")
    if text.endswith(".0"):
        text = text[:-2]
    return f"Repair cost is {text}% of purchase cost"


def _warranty_note(expiry: date | None, today: date | None) -> str | None:
    """Supporting warranty text. Never used as a health reason."""
    if warranty_status(expiry, today) != "EXPIRING_SOON":
        return None
    days = warranty_days_remaining(expiry, today)
    if days == 0:
        return "Expires today"
    if days == 1:
        return "Expires in 1 day"
    if days is not None and days > 0:
        return f"Expires in {days} days"
    return "Expires within 30 days"


def _condition_indicator(condition: str | None) -> AssetHealthIndicatorOut | None:
    if condition == "Damaged":
        return AssetHealthIndicatorOut(
            rule="condition",
            level="ATTENTION",
            message="Asset condition is Damaged",
        )
    if condition == "Beyond Repair":
        return AssetHealthIndicatorOut(
            rule="condition",
            level="CRITICAL",
            message="Asset is marked Beyond Repair",
        )
    if condition == "Obsolete":
        return AssetHealthIndicatorOut(
            rule="condition",
            level="CRITICAL",
            message="Asset is marked Obsolete",
        )
    return None


def _open_repair_indicator(status: str | None) -> AssetHealthIndicatorOut | None:
    if status != UNDER_REPAIR_STATUS:
        return None
    return AssetHealthIndicatorOut(
        rule="open_repair",
        level="ATTENTION",
        message="Asset is currently under repair",
    )


def _repair_count_indicator(repair_count: int) -> AssetHealthIndicatorOut | None:
    if repair_count >= CRITICAL_REPAIR_COUNT:
        level = "CRITICAL"
    elif repair_count >= ATTENTION_REPAIR_COUNT:
        level = "ATTENTION"
    else:
        return None
    return AssetHealthIndicatorOut(
        rule="repair_count",
        level=level,
        message=f"{repair_count} completed repairs recorded",
    )


def _repair_cost_indicator(
    repair_cost: Decimal | None,
    purchase_cost: Decimal | None,
) -> AssetHealthIndicatorOut | None:
    if purchase_cost is None or purchase_cost <= 0 or repair_cost is None:
        return None
    ratio = repair_cost / purchase_cost
    if ratio > CRITICAL_COST_RATIO:
        level = "CRITICAL"
    elif ratio > ATTENTION_COST_RATIO:
        level = "ATTENTION"
    else:
        return None
    return AssetHealthIndicatorOut(
        rule="repair_cost",
        level=level,
        message=_cost_message(repair_cost, purchase_cost),
    )


def _overall(indicators: list[AssetHealthIndicatorOut]) -> str:
    levels = {item.level for item in indicators}
    if "CRITICAL" in levels:
        return "CRITICAL"
    if "ATTENTION" in levels:
        return "ATTENTION"
    return "HEALTHY"


def assess_asset_health(
    *,
    asset_id: int,
    purchase_cost: Decimal | None,
    warranty_expiry: date | None,
    repair_count: int,
    repair_cost: Decimal | None,
    condition: str | None = None,
    status: str | None = None,
    today: date | None = None,
) -> AssetHealthOut:
    """Explain the current health level from already-loaded source values."""
    if repair_count <= 0:
        repair_count = 0
        if repair_cost is None:
            repair_cost = Decimal("0.00")

    indicators = [
        item
        for item in (
            _condition_indicator(condition),
            _open_repair_indicator(status),
            _repair_count_indicator(repair_count),
            _repair_cost_indicator(repair_cost, purchase_cost),
        )
        if item is not None
    ]
    level = _overall(indicators)
    return AssetHealthOut(
        asset_id=asset_id,
        status=level,
        summary=_SUMMARIES[level],
        reasons=[item.message for item in indicators],
        indicators=indicators,
        repair_count=repair_count,
        repair_cost=repair_cost,
        purchase_cost=purchase_cost,
        warranty_status=warranty_status(warranty_expiry, today),
        warranty_days_remaining=warranty_days_remaining(warranty_expiry, today),
        warranty_note=_warranty_note(warranty_expiry, today),
    )


def build_asset_health(db: Session, asset_id: int, today: date | None = None) -> AssetHealthOut | None:
    """Load one asset and its completed-repair totals, then assess health.

    In-progress and cancelled repairs are excluded. Returns None when the asset
    does not exist. Uses one asset lookup and one aggregate query.
    """
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if asset is None:
        return None
    repair_count, repair_cost = summarize_repairs(
        db,
        asset.id,
        status=COMPLETED_REPAIR_STATUS,
    )
    return assess_asset_health(
        asset_id=asset.id,
        purchase_cost=asset.purchase_cost,
        warranty_expiry=asset.warranty_expiry_date,
        repair_count=repair_count,
        repair_cost=repair_cost,
        condition=asset.condition,
        status=asset.status,
        today=today,
    )
