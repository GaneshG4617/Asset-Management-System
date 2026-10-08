"""Rule-based asset health from condition, open repair, completed repairs, and age.

Warranty never affects health; it is shown in the asset snapshot.
Age affects health only when the asset type tracks lifecycle and has a useful life.
With a useful life, purchase cost and age date, a straight-line current value is
calculated and repair cost is also compared with it.
Dumped and lost assets are OUT_OF_SERVICE: the health rules are not applied to them.
Checks that cannot run because a source value is missing are listed in missing_data,
so a HEALTHY result never hides that part of the assessment was skipped.

Health is calculated on read. assets.health_status keeps only the last recorded
level so that a change can be written to the asset history (record_health).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import Session, joinedload

from app.models.asset import Asset
from app.schemas.asset import AssetHealthIndicatorOut, AssetHealthOut
from app.services.history import append_history
from app.services.repairs import RepairTotals, repair_totals_by_asset

logger = logging.getLogger(__name__)

# Thresholds live here so later calibration changes one place.
ATTENTION_REPAIR_COUNT = 3
CRITICAL_REPAIR_COUNT = 5
ATTENTION_COST_RATIO = Decimal("0.25")
CRITICAL_COST_RATIO = Decimal("0.50")
ATTENTION_LIFE_RATIO = Decimal("0.80")
# Repair frequency: completed repairs sent for repair within the recent window.
RECENT_REPAIR_WINDOW_DAYS = 365
RECENT_ATTENTION_REPAIR_COUNT = 2
RECENT_CRITICAL_REPAIR_COUNT = 3
# Straight-line depreciation over the asset type's useful life, keeping a residual
# value at the end (Companies Act Schedule II style). Repair cost is compared with
# this current value in addition to the purchase-cost rule.
RESIDUAL_VALUE_RATIO = Decimal("0.05")
ATTENTION_VALUE_RATIO = Decimal("0.50")
CRITICAL_VALUE_RATIO = Decimal("1.00")
UNDER_REPAIR_STATUS = "UNDER_REPAIR"
OUT_OF_SERVICE_REASONS = {
    "DUMPED": "Asset has been dumped",
    "LOST": "Asset is marked Lost",
}
LAPTOP_DESKTOP_CODES = frozenset({"LAPTOP", "DESKTOP"})
AGE_SOURCE_FIRST_ACTIVE = "FIRST_ACTIVE_DATE"
AGE_SOURCE_IN_SERVICE = "IN_SERVICE_DATE"
AGE_SOURCE_PURCHASE = "PURCHASE_DATE"

_SUMMARIES = {
    "HEALTHY": "No significant health issues detected.",
    "ATTENTION": "This asset has conditions that should be reviewed.",
    "CRITICAL": "This asset has a significant health problem.",
    "OUT_OF_SERVICE": "This asset is no longer in service. Health checks do not apply.",
}
HEALTHY_WITH_GAPS_SUMMARY = "No issues found, but some checks could not run."
LEVEL_LABELS = {
    "HEALTHY": "Healthy",
    "ATTENTION": "Attention",
    "CRITICAL": "Critical",
    "OUT_OF_SERVICE": "Out of service",
}
HEALTH_CHANGED_ACTION = "HEALTH_CHANGED"
SYSTEM_ACTOR = "System"


def _cost_message(repair_cost: Decimal, base: Decimal, label: str = "purchase cost") -> str:
    percent = (repair_cost / base) * Decimal(100)
    shown = percent.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    text = format(shown, "f")
    if text.endswith(".0"):
        text = text[:-2]
    return f"Repair cost is {text}% of {label}"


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


def _recent_repair_indicator(recent_count: int) -> AssetHealthIndicatorOut | None:
    if recent_count >= RECENT_CRITICAL_REPAIR_COUNT:
        level = "CRITICAL"
    elif recent_count >= RECENT_ATTENTION_REPAIR_COUNT:
        level = "ATTENTION"
    else:
        return None
    return AssetHealthIndicatorOut(
        rule="recent_repairs",
        level=level,
        message=f"{recent_count} completed repairs in the last 12 months",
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


def _current_value(
    purchase_cost: Decimal | None,
    asset_age_years: Decimal | None,
    useful_life_years: Decimal | None,
) -> Decimal | None:
    """Straight-line value today. Never falls below the residual value.

    None when purchase cost, a usable age date, or the useful life is missing.
    """
    if purchase_cost is None or purchase_cost <= 0:
        return None
    if asset_age_years is None or useful_life_years is None or useful_life_years <= 0:
        return None
    used = min(asset_age_years / useful_life_years, Decimal(1))
    depreciable = purchase_cost * (Decimal(1) - RESIDUAL_VALUE_RATIO)
    value = purchase_cost - depreciable * used
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _repair_value_indicator(
    repair_cost: Decimal | None,
    current_value: Decimal | None,
) -> AssetHealthIndicatorOut | None:
    if current_value is None or current_value <= 0 or repair_cost is None:
        return None
    ratio = repair_cost / current_value
    if ratio > CRITICAL_VALUE_RATIO:
        level = "CRITICAL"
    elif ratio > ATTENTION_VALUE_RATIO:
        level = "ATTENTION"
    else:
        return None
    return AssetHealthIndicatorOut(
        rule="repair_value",
        level=level,
        message=_cost_message(repair_cost, current_value, "current value"),
    )


def _missing_data(
    *,
    asset_type_code: str | None,
    repair_count: int,
    purchase_cost: Decimal | None,
    age_date: date | None,
    useful_life_years: Decimal | None,
    track_lifecycle: bool,
) -> list[str]:
    """Checks that could not run because a source value is not recorded.

    Age and expected life are not reported for types that do not track lifecycle.
    """
    gaps: list[str] = []
    if repair_count > 0 and (purchase_cost is None or purchase_cost <= 0):
        gaps.append("Purchase cost is not recorded, so repair cost could not be compared")
    if not track_lifecycle:
        return gaps
    if age_date is None:
        code = (asset_type_code or "").strip().upper()
        preferred = "first active" if code in LAPTOP_DESKTOP_CODES else "in-service"
        gaps.append(f"Asset age is unknown: no {preferred} or purchase date is recorded")
    if useful_life_years is None:
        gaps.append("Expected useful life is not set for this asset type (Assets > Manage types)")
    return gaps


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
    recent_repair_count: int = 0,
    repairs_without_cost: int = 0,
    track_lifecycle: bool = True,
    open_repair_cost: Decimal | None = None,
) -> AssetHealthOut:
    """Explain the current health level from already-loaded source values.

    manufacturing_date is intentionally not accepted. It is not an age source.
    recent_repair_count is the completed repairs sent within RECENT_REPAIR_WINDOW_DAYS.
    repairs_without_cost is the completed repairs that have no recorded cost.
    track_lifecycle False skips the lifecycle and current-value rules.
    open_repair_cost is reported for display and never used by a rule.
    """
    if repair_count <= 0:
        repair_count = 0
        if repair_cost is None:
            repair_cost = Decimal("0.00")
    recent_repair_count = min(max(recent_repair_count, 0), repair_count)
    repairs_without_cost = min(max(repairs_without_cost, 0), repair_count)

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
    if track_lifecycle:
        lifecycle = (
            _lifecycle_indicator(age_date, configured_life, reference_day)
            if age_date is not None and configured_life is not None
            else None
        )
        current_value = _current_value(purchase_cost, asset_age, configured_life)
    else:
        lifecycle = None
        current_value = None

    out_of_service = OUT_OF_SERVICE_REASONS.get((status or "").strip().upper())
    if out_of_service is not None:
        indicators: list[AssetHealthIndicatorOut] = []
        reasons = [out_of_service]
        missing: list[str] = []
        current_value = None
        level = "OUT_OF_SERVICE"
        summary = _SUMMARIES[level]
    else:
        indicators = [
            item
            for item in (
                _condition_indicator(condition),
                _open_repair_indicator(status),
                _repair_count_indicator(repair_count),
                _recent_repair_indicator(recent_repair_count),
                _repair_cost_indicator(repair_cost, purchase_cost),
                _repair_value_indicator(repair_cost, current_value),
                lifecycle,
            )
            if item is not None
        ]
        reasons = [item.message for item in indicators]
        missing = _missing_data(
            asset_type_code=asset_type_code,
            repair_count=repair_count,
            purchase_cost=purchase_cost,
            age_date=age_date,
            useful_life_years=configured_life,
            track_lifecycle=track_lifecycle,
        )
        level = _overall(indicators)
        summary = HEALTHY_WITH_GAPS_SUMMARY if level == "HEALTHY" and missing else _SUMMARIES[level]
    return AssetHealthOut(
        asset_id=asset_id,
        status=level,
        summary=summary,
        reasons=reasons,
        indicators=indicators,
        missing_data=missing,
        repair_count=repair_count,
        recent_repair_count=recent_repair_count,
        repairs_without_cost=repairs_without_cost,
        repair_cost=repair_cost,
        purchase_cost=purchase_cost,
        current_value=current_value,
        open_repair_cost=open_repair_cost,
        lifecycle_tracked=track_lifecycle,
        asset_age_years=asset_age,
        age_source=age_source,
        age_date=age_date,
        useful_life_years=configured_life,
    )


def primary_reason(health: AssetHealthOut) -> str | None:
    """The reason that sets the level: the first one at the overall level, else the first reason."""
    for item in health.indicators:
        if item.level == health.status:
            return item.message
    return health.reasons[0] if health.reasons else None


def _assess_loaded(asset: Asset, repairs: RepairTotals, today: date) -> AssetHealthOut:
    asset_type = asset.asset_type
    return assess_asset_health(
        asset_id=asset.id,
        purchase_cost=asset.purchase_cost,
        repair_count=repairs.count,
        repair_cost=repairs.cost,
        condition=asset.condition,
        status=asset.status,
        today=today,
        asset_type_code=asset_type.code if asset_type else None,
        first_active_date=asset.first_active_date,
        in_service_date=asset.in_service_date,
        purchase_date=asset.purchase_date,
        useful_life_years=asset_type.useful_life_years if asset_type else None,
        recent_repair_count=repairs.recent,
        repairs_without_cost=repairs.uncosted,
        track_lifecycle=asset_type.track_lifecycle if asset_type else True,
        open_repair_cost=repairs.open_cost,
    )


def build_health_map(
    db: Session,
    assets: Iterable[Asset],
    today: date | None = None,
) -> dict[int, AssetHealthOut]:
    """Assess many already-loaded assets with one grouped repair query.

    Load assets with joinedload(Asset.asset_type) to avoid one type query per asset.
    """
    reference_day = today or date.today()
    loaded = list(assets)
    totals = repair_totals_by_asset(
        db,
        (asset.id for asset in loaded),
        recent_since=reference_day - timedelta(days=RECENT_REPAIR_WINDOW_DAYS),
    )
    return {
        asset.id: _assess_loaded(asset, totals[asset.id], reference_day)
        for asset in loaded
    }


def build_asset_health(db: Session, asset_id: int, today: date | None = None) -> AssetHealthOut | None:
    """Load one asset and assess it. Returns None when the asset does not exist."""
    asset = (
        db.query(Asset)
        .options(joinedload(Asset.asset_type))
        .filter(Asset.id == asset_id)
        .first()
    )
    if asset is None:
        return None
    return build_health_map(db, [asset], today)[asset.id]


def _change_description(old: str, new: str, reasons: list[str]) -> str:
    text = f"Health changed from {LEVEL_LABELS.get(old, old)} to {LEVEL_LABELS.get(new, new)}"
    if new in ("ATTENTION", "CRITICAL") and reasons:
        text += ": " + "; ".join(reasons)
    return text


def record_health(
    db: Session,
    health_map: Mapping[int, AssetHealthOut],
    *,
    performed_by: str,
    today: date | None = None,
) -> int:
    """Store each asset's current level and log real changes to its history.

    The stored value is re-read under a row lock before it changes, so two processes
    recording the same change write one history entry. The first recording is a
    silent baseline, and moves into or out of OUT_OF_SERVICE are not logged because
    dumping, losing and finding an asset already have their own history entries.
    Commits and returns the number of history entries written.
    """
    if not health_map:
        return 0
    stored = dict(
        db.query(Asset.id, Asset.health_status).filter(Asset.id.in_(list(health_map))).all()
    )
    candidates = [
        asset_id
        for asset_id, health in health_map.items()
        if asset_id in stored and stored[asset_id] != health.status
    ]
    written = 0
    for asset_id in sorted(candidates):
        health = health_map[asset_id]
        old = (
            db.query(Asset.health_status)
            .filter(Asset.id == asset_id)
            .with_for_update()
            .scalar()
        )
        if old == health.status:
            continue
        db.query(Asset).filter(Asset.id == asset_id).update(
            {Asset.health_status: health.status},
            synchronize_session=False,
        )
        if old is None or "OUT_OF_SERVICE" in (old, health.status):
            continue
        append_history(
            db,
            asset_id=asset_id,
            action=HEALTH_CHANGED_ACTION,
            description=_change_description(old, health.status, health.reasons),
            performed_by=performed_by,
            event_date=today or date.today(),
            metadata={"from": old, "to": health.status, "reasons": health.reasons},
        )
        written += 1
    db.commit()
    return written


def safe_record_health(
    db: Session,
    health_map: Mapping[int, AssetHealthOut],
    *,
    performed_by: str,
) -> int:
    """record_health that never raises. Health history must not break an action or a page."""
    try:
        return record_health(db, health_map, performed_by=performed_by)
    except Exception:  # noqa: BLE001 - bookkeeping only; the next recording retries
        db.rollback()
        logger.exception("Could not record asset health")
        return 0


def sync_asset_health(
    db: Session,
    asset_ids: Iterable[int] | None = None,
    *,
    performed_by: str = SYSTEM_ACTOR,
) -> int:
    """Recalculate and record health for the given assets, or for every asset when None.

    Called after an asset-changing action, after an asset type change, from the
    dashboard and health endpoints, and at startup. Never raises.
    """
    try:
        query = db.query(Asset).options(joinedload(Asset.asset_type))
        if asset_ids is not None:
            ids = sorted(set(asset_ids))
            if not ids:
                return 0
            query = query.filter(Asset.id.in_(ids))
        health_map = build_health_map(db, query.all())
    except Exception:  # noqa: BLE001 - bookkeeping only; the next recording retries
        db.rollback()
        logger.exception("Could not calculate asset health")
        return 0
    return safe_record_health(db, health_map, performed_by=performed_by)
