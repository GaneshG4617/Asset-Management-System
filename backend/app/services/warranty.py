"""Warranty period, expiry, and status helpers."""

from __future__ import annotations

from datetime import date

from dateutil.relativedelta import relativedelta

ALLOWED_WARRANTY_MONTHS = frozenset({3, 6, 12, 24, 36, 60})
EXPIRING_SOON_DAYS = 30


def compute_warranty_expiry(purchase_date: date | None, warranty_months: int | None) -> date | None:
    if purchase_date is None or not warranty_months:
        return None
    return purchase_date + relativedelta(months=warranty_months)


def warranty_status(expiry: date | None, today: date | None = None) -> str:
    if expiry is None:
        return "NONE"
    on = today or date.today()
    if expiry < on:
        return "EXPIRED"
    if (expiry - on).days <= EXPIRING_SOON_DAYS:
        return "EXPIRING_SOON"
    return "ACTIVE"


def warranty_days_remaining(expiry: date | None, today: date | None = None) -> int | None:
    """Calendar days from the server date until warranty expiry.

    None when no expiry is recorded. Zero means the warranty ends today.
    A negative value means it has already expired.
    """
    if not isinstance(expiry, date):
        return None
    on = today if isinstance(today, date) else date.today()
    try:
        return (expiry - on).days
    except (TypeError, OverflowError):
        return None


def apply_warranty(asset) -> None:
    asset.warranty_expiry_date = compute_warranty_expiry(asset.purchase_date, asset.warranty_months)
