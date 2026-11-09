"""Stored vs effective software subscription status and renewal windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

RENEWAL_WINDOWS = (90, 60, 30, 14, 7)

TERMINAL_STORED = frozenset({"ARCHIVED", "SUSPENDED", "CANCELLED"})


@dataclass(frozen=True)
class StatusView:
    stored_status: str
    effective_status: str
    renewal_state: str
    days_until_renewal: int | None
    health_level: str | None  # critical | warning | None
    health_reasons: tuple[str, ...]


def _days_until(target: date | None, today: date) -> int | None:
    if target is None:
        return None
    return (target - today).days


def renewal_window_match(days_until: int | None, within_days: int) -> bool:
    if days_until is None:
        return False
    return 0 <= days_until <= within_days


def compute_status(
    *,
    stored_status: str,
    license_model: str,
    billing_cycle: str,
    renewal_date: date | None,
    trial_end_date: date | None,
    cancellation_effective_date: date | None,
    auto_renew: bool,
    period_cost: Any = None,
    today: date | None = None,
) -> StatusView:
    today = today or date.today()
    stored = (stored_status or "").upper()
    model = (license_model or "").upper()
    cycle = (billing_cycle or "").upper()
    days = _days_until(renewal_date, today)
    reasons: list[str] = []

    def view(
        effective: str,
        renewal_state: str,
        *,
        health: str | None = None,
        extra: list[str] | None = None,
    ) -> StatusView:
        all_reasons = tuple(reasons + (extra or []))
        return StatusView(
            stored_status=stored,
            effective_status=effective,
            renewal_state=renewal_state,
            days_until_renewal=days,
            health_level=health,
            health_reasons=all_reasons,
        )

    if stored == "ARCHIVED":
        return view("ARCHIVED", "NOT_APPLICABLE")
    if stored == "SUSPENDED":
        return view("SUSPENDED", "NOT_APPLICABLE", health="warning", extra=["Suspended"])
    if stored == "CANCELLED":
        return view("CANCELLED", "NOT_APPLICABLE")

    if (
        cancellation_effective_date is not None
        and cancellation_effective_date < today
        and stored not in TERMINAL_STORED
    ):
        return view("CANCELLED", "NOT_APPLICABLE")

    if stored == "PENDING":
        return view("PENDING", "NOT_APPLICABLE")
    if stored == "EXPIRED":
        return view("EXPIRED", "OVERDUE", health="critical", extra=["Expired"])

    perpetual_or_one_time = model == "PERPETUAL" or cycle == "ONE_TIME"
    if perpetual_or_one_time:
        if renewal_date is None:
            return view(stored, "NOT_APPLICABLE")
        if renewal_date < today:
            return view(stored, "NOT_APPLICABLE")
        if renewal_date == today:
            return view(stored, "DUE", health="warning", extra=["Support date due"])
        return view(stored, "UPCOMING", health="warning", extra=["Support date upcoming"])

    if stored == "TRIAL":
        if trial_end_date is None:
            return view(
                "TRIAL",
                "MISSING",
                health="warning",
                extra=["Missing trial end date"],
            )
        if trial_end_date >= today:
            return view("TRIAL", "UPCOMING" if trial_end_date > today else "DUE")
        return view("EXPIRED", "OVERDUE", health="critical", extra=["Trial ended"])

    # USAGE / CONSUMPTION without a renewal date stay on stored status.
    if renewal_date is None:
        if period_cost is None and model not in {"USAGE", "CONSUMPTION"}:
            reasons.append("Missing price")
        return view(
            stored,
            "MISSING",
            health="warning",
            extra=["Missing renewal date"],
        )

    if renewal_date < today:
        if auto_renew and stored in {"ACTIVE", "RENEWING"}:
            return view(
                stored,
                "AWAITING_CONFIRMATION",
                health="warning",
                extra=["Awaiting renewal confirmation"],
            )
        if not auto_renew and stored in {"ACTIVE", "RENEWING"}:
            return view(
                "EXPIRED",
                "OVERDUE",
                health="critical",
                extra=["Renewal overdue"],
            )
        return view(stored, "OVERDUE", health="warning")

    if renewal_date == today:
        return view(stored, "DUE", health="warning", extra=["Renewal due"])

    health = None
    extra: list[str] = []
    if any(renewal_window_match(days, window) for window in RENEWAL_WINDOWS):
        health = "warning"
        extra.append("Renewal upcoming")
    if period_cost is None:
        health = "warning"
        extra.append("Missing price")
    return view(stored, "UPCOMING", health=health, extra=extra)


def in_renewal_window(
    *,
    renewal_date: date | None,
    within_days: int,
    today: date | None = None,
    include_awaiting: bool = True,
    auto_renew: bool = False,
    stored_status: str = "ACTIVE",
    license_model: str = "",
    billing_cycle: str = "",
    trial_end_date: date | None = None,
    cancellation_effective_date: date | None = None,
) -> bool:
    today = today or date.today()
    status = compute_status(
        stored_status=stored_status,
        license_model=license_model,
        billing_cycle=billing_cycle,
        renewal_date=renewal_date,
        trial_end_date=trial_end_date,
        cancellation_effective_date=cancellation_effective_date,
        auto_renew=auto_renew,
        today=today,
    )
    if status.effective_status in {"ARCHIVED", "CANCELLED"}:
        return False
    if status.renewal_state == "AWAITING_CONFIRMATION":
        return include_awaiting
    if status.renewal_state in {"DUE", "OVERDUE", "UPCOMING"}:
        days = status.days_until_renewal
        if days is None:
            return False
        if days < 0:
            return status.renewal_state in {"OVERDUE", "AWAITING_CONFIRMATION"}
        return renewal_window_match(days, within_days)
    return False
