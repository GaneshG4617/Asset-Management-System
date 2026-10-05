"""Rule-based asset health from condition, open repair, completed repairs, and age.

Warranty coverage is reported beside the result and does not change the level.
Age affects health only when the asset type has a useful life configured.
Health is calculated on read and is not written back to the asset.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import Session, joinedload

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
ATTENTION_LIFE_RATIO = Decimal("0.80")
UNDER_REPAIR_STATUS = "UNDER_REPAIR"
LAPTOP_DESKTOP_CODES = frozenset({"LAPTOP", "DESKTOP"})
AGE_SOURCE_FIRST_ACTIVE = "FIRST_ACTIVE_DATE"
AGE_SOURCE_IN_SERVICE = "IN_SERVICE_DATE"
AGE_SOURCE_PURCHASE = "PURCHASE_DATE"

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


def _add_years(start: date, years: Decimal) -> date:
    """Move a date forward by decimal years using the length of each calendar year."""
    whole = int(years.to_integral_value(rounding=ROUND_DOWN))
    fraction = years - Decimal(whole)
    boundary = start + relativedelta(years=whole)
    if fraction <= 0:
        return boundary
    next_year = boundary + relativedelta(years=1)
    span = Decimal((next_year - boundary).days)
    extra_days = int((fraction * span).to_integral_value(rounding=ROUND_HALF_UP))
    return boundary + timedelta(days=extra_days)


def _elapsed_years(start: date, today: date) -> Decimal:
    """Actual elapsed years. Display rounding must not be used for the health rule."""
    if today <= start:
        return Decimal("0.0000")
    whole = relativedelta(today, start).years
    anchor = start + relativedelta(years=whole)
    if today == anchor:
        return Decimal(whole).quantize(Decimal("0.0001"))
    next_year = anchor + relativedelta(years=1)
    span = Decimal((next_year - anchor).days)
    extra = Decimal((today - anchor).days) / span
    return (Decimal(whole) + extra).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _usable_date(value: date | None, today: date) -> date | None:
    if value is None or value > today:
        return None
    return value


def _select_age_date(
    *,
    asset_type_code: str | None,
    first_active_date: date | None,
    in_service_date: date | None,
    purchase_date: date | None,
    today: date,
) -> tuple[date | None, str | None]:
    """Laptop/Desktop prefer first active date. Other types prefer in-service date.

    Purchase date is the only fallback. Manufacturing date is never an age source.
    A future date is skipped so age cannot be negative.
    """
    code = (asset_type_code or "").strip().upper()
    if code in LAPTOP_DESKTOP_CODES:
        preferred = _usable_date(first_active_date, today)
        if preferred is not None:
            return preferred, AGE_SOURCE_FIRST_ACTIVE
    else:
        preferred = _usable_date(in_service_date, today)
        if preferred is not None:
            return preferred, AGE_SOURCE_IN_SERVICE
    purchase = _usable_date(purchase_date, today)
    if purchase is not None:
        return purchase, AGE_SOURCE_PURCHASE
    return None, None


def _lifecycle_indicator(
    age_date: date,
    useful_life_years: Decimal,
    today: date,
) -> AssetHealthIndicatorOut | None:
    attention_on = _add_years(age_date, useful_life_years * ATTENTION_LIFE_RATIO)
    end_of_life = _add_years(age_date, useful_life_years)
    if today >= end_of_life:
        level = "CRITICAL"
        message = "Asset has exceeded its expected useful life."
    elif today >= attention_on:
        level = "ATTENTION"
        message = "Asset is approaching the end of its expected useful life."
    else:
        return None
    return AssetHealthIndicatorOut(rule="lifecycle", level=level, message=message)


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
    asset_type_code: str | None = None,
    first_active_date: date | None = None,
    in_service_date: date | None = None,
    purchase_date: date | None = None,
    useful_life_years: Decimal | None = None,
) -> AssetHealthOut:
    """Explain the current health level from already-loaded source values.

    manufacturing_date is intentionally not accepted. It is not an age source.
    """
    if repair_count <= 0:
        repair_count = 0
        if repair_cost is None:
            repair_cost = Decimal("0.00")

    reference_day = today or date.today()
    age_date, age_source = _select_age_date(
        asset_type_code=asset_type_code,
        first_active_date=first_active_date,
        in_service_date=in_service_date,
        purchase_date=purchase_date,
        today=reference_day,
    )
    asset_age = _elapsed_years(age_date, reference_day) if age_date is not None else None
    configured_life = useful_life_years if useful_life_years is not None and useful_life_years > 0 else None
    lifecycle = (
        _lifecycle_indicator(age_date, configured_life, reference_day)
        if age_date is not None and configured_life is not None
        else None
    )

    indicators = [
        item
        for item in (
            _condition_indicator(condition),
            _open_repair_indicator(status),
            _repair_count_indicator(repair_count),
            _repair_cost_indicator(repair_cost, purchase_cost),
            lifecycle,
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
        warranty_status=warranty_status(warranty_expiry, reference_day),
        warranty_days_remaining=warranty_days_remaining(warranty_expiry, reference_day),
        warranty_note=_warranty_note(warranty_expiry, reference_day),
        asset_age_years=asset_age,
        age_source=age_source,
        age_date=age_date,
        useful_life_years=configured_life,
    )


def build_asset_health(db: Session, asset_id: int, today: date | None = None) -> AssetHealthOut | None:
    """Load one asset and its completed-repair totals, then assess health.

    In-progress and cancelled repairs are excluded. Returns None when the asset
    does not exist. Uses one asset lookup and one aggregate query.
    """
    asset = (
        db.query(Asset)
        .options(joinedload(Asset.asset_type))
        .filter(Asset.id == asset_id)
        .first()
    )
    if asset is None:
        return None
    repair_count, repair_cost = summarize_repairs(
        db,
        asset.id,
        status=COMPLETED_REPAIR_STATUS,
    )
    useful_life = asset.asset_type.useful_life_years if asset.asset_type else None
    return assess_asset_health(
        asset_id=asset.id,
        purchase_cost=asset.purchase_cost,
        warranty_expiry=asset.warranty_expiry_date,
        repair_count=repair_count,
        repair_cost=repair_cost,
        condition=asset.condition,
        status=asset.status,
        today=today,
        asset_type_code=asset.asset_type.code if asset.asset_type else None,
        first_active_date=asset.first_active_date,
        in_service_date=asset.in_service_date,
        purchase_date=asset.purchase_date,
        useful_life_years=useful_life,
    )
