"""Stored vs effective software status, renewal state, and windows. No database."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.services.software_health import (
    RENEWAL_WINDOWS,
    compute_status,
    in_renewal_window,
    renewal_window_match,
)

TODAY = date(2026, 6, 15)


def _status(**overrides):
    base = dict(
        stored_status="ACTIVE",
        license_model="PER_USER",
        billing_cycle="ANNUAL",
        renewal_date=TODAY + timedelta(days=200),
        trial_end_date=None,
        cancellation_effective_date=None,
        auto_renew=False,
        period_cost=Decimal("100.00"),
        today=TODAY,
    )
    base.update(overrides)
    return compute_status(**base)


@pytest.mark.unit
def test_archived_wins_over_everything():
    view = _status(stored_status="ARCHIVED", renewal_date=TODAY - timedelta(days=10))
    assert view.effective_status == "ARCHIVED"
    assert view.renewal_state == "NOT_APPLICABLE"
    assert view.health_level is None


@pytest.mark.unit
@pytest.mark.parametrize("offset", [-30, 30])
def test_suspended_stays_suspended_for_past_or_future_dates(offset):
    view = _status(stored_status="SUSPENDED", renewal_date=TODAY + timedelta(days=offset))
    assert view.effective_status == "SUSPENDED"
    assert view.health_level == "warning"


@pytest.mark.unit
def test_stored_cancelled_is_immediate_even_with_a_future_renewal():
    view = _status(stored_status="CANCELLED", renewal_date=TODAY + timedelta(days=100))
    assert view.effective_status == "CANCELLED"
    assert view.renewal_state == "NOT_APPLICABLE"


@pytest.mark.unit
def test_cancel_at_period_end_follows_stored_status_through_the_last_day():
    last_day = _status(cancellation_effective_date=TODAY)
    assert last_day.effective_status == "ACTIVE"
    after = _status(cancellation_effective_date=TODAY - timedelta(days=1))
    assert after.effective_status == "CANCELLED"
    future = _status(cancellation_effective_date=TODAY + timedelta(days=5))
    assert future.effective_status == "ACTIVE"


@pytest.mark.unit
def test_cancellation_date_does_not_override_the_terminal_stored_statuses():
    view = _status(
        stored_status="SUSPENDED",
        cancellation_effective_date=TODAY - timedelta(days=1),
    )
    assert view.effective_status == "SUSPENDED"


@pytest.mark.unit
def test_pending_is_not_expired_by_a_past_date():
    view = _status(stored_status="PENDING", renewal_date=TODAY - timedelta(days=30))
    assert view.effective_status == "PENDING"


@pytest.mark.unit
@pytest.mark.parametrize("auto_renew", [True, False])
def test_stored_expired_stays_expired_even_with_auto_renew(auto_renew):
    view = _status(
        stored_status="EXPIRED",
        auto_renew=auto_renew,
        renewal_date=TODAY + timedelta(days=30),
    )
    assert view.effective_status == "EXPIRED"
    assert view.health_level == "critical"


@pytest.mark.unit
@pytest.mark.parametrize(
    "overrides",
    [
        dict(license_model="PERPETUAL", billing_cycle="ONE_TIME"),
        dict(license_model="PER_USER", billing_cycle="ONE_TIME"),
        dict(license_model="PERPETUAL", billing_cycle="ANNUAL"),
    ],
)
def test_one_time_and_perpetual_are_never_auto_expired(overrides):
    for renewal in (None, TODAY - timedelta(days=400)):
        view = _status(renewal_date=renewal, **overrides)
        assert view.effective_status == "ACTIVE"
        assert view.renewal_state == "NOT_APPLICABLE"
        assert view.health_level is None


@pytest.mark.unit
def test_perpetual_support_date_is_an_optional_reminder():
    due = _status(license_model="PERPETUAL", billing_cycle="ONE_TIME", renewal_date=TODAY)
    assert due.renewal_state == "DUE"
    assert due.effective_status == "ACTIVE"
    upcoming = _status(
        license_model="PERPETUAL",
        billing_cycle="ONE_TIME",
        renewal_date=TODAY + timedelta(days=10),
    )
    assert upcoming.renewal_state == "UPCOMING"
    assert upcoming.effective_status == "ACTIVE"


@pytest.mark.unit
def test_trial_without_end_date_keeps_trial_and_warns():
    view = _status(stored_status="TRIAL", trial_end_date=None, renewal_date=None)
    assert view.effective_status == "TRIAL"
    assert view.renewal_state == "MISSING"
    assert view.health_level == "warning"
    assert "Missing trial end date" in view.health_reasons


@pytest.mark.unit
def test_trial_end_boundary_today_is_still_a_trial():
    today = _status(stored_status="TRIAL", trial_end_date=TODAY)
    assert today.effective_status == "TRIAL"
    assert today.renewal_state == "DUE"
    tomorrow = _status(stored_status="TRIAL", trial_end_date=TODAY + timedelta(days=1))
    assert tomorrow.effective_status == "TRIAL"
    yesterday = _status(stored_status="TRIAL", trial_end_date=TODAY - timedelta(days=1))
    assert yesterday.effective_status == "EXPIRED"
    assert yesterday.health_level == "critical"


@pytest.mark.unit
def test_auto_renew_past_date_is_awaiting_confirmation_not_expired():
    for stored in ("ACTIVE", "RENEWING"):
        view = _status(
            stored_status=stored,
            auto_renew=True,
            renewal_date=TODAY - timedelta(days=1),
        )
        assert view.effective_status == stored
        assert view.renewal_state == "AWAITING_CONFIRMATION"
        assert view.health_level == "warning"


@pytest.mark.unit
def test_auto_renew_off_past_date_is_expired_and_overdue():
    for stored in ("ACTIVE", "RENEWING"):
        view = _status(
            stored_status=stored,
            auto_renew=False,
            renewal_date=TODAY - timedelta(days=1),
        )
        assert view.effective_status == "EXPIRED"
        assert view.renewal_state == "OVERDUE"
        assert view.stored_status == stored
        assert view.health_level == "critical"


@pytest.mark.unit
def test_renewal_date_today_is_due_and_still_in_term():
    view = _status(renewal_date=TODAY)
    assert view.effective_status == "ACTIVE"
    assert view.renewal_state == "DUE"
    assert view.days_until_renewal == 0


@pytest.mark.unit
def test_renewal_date_tomorrow_is_upcoming():
    view = _status(renewal_date=TODAY + timedelta(days=1))
    assert view.effective_status == "ACTIVE"
    assert view.renewal_state == "UPCOMING"
    assert view.days_until_renewal == 1


@pytest.mark.unit
def test_missing_renewal_date_on_a_recurring_plan_is_not_expiry():
    view = _status(renewal_date=None)
    assert view.effective_status == "ACTIVE"
    assert view.renewal_state == "MISSING"
    assert view.health_level == "warning"


@pytest.mark.unit
def test_usage_without_renewal_date_stays_on_stored_status():
    view = _status(license_model="USAGE", billing_cycle="USAGE", renewal_date=None, period_cost=None)
    assert view.effective_status == "ACTIVE"
    assert view.renewal_state == "MISSING"


@pytest.mark.unit
def test_usage_with_a_past_renewal_date_follows_recurring_rules():
    view = _status(
        license_model="USAGE",
        billing_cycle="USAGE",
        renewal_date=TODAY - timedelta(days=2),
        auto_renew=False,
    )
    assert view.effective_status == "EXPIRED"
    assert view.renewal_state == "OVERDUE"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("days", "window", "expected"),
    [
        (0, 7, True),
        (7, 7, True),
        (8, 7, False),
        (14, 14, True),
        (15, 14, False),
        (30, 30, True),
        (60, 60, True),
        (90, 90, True),
        (91, 90, False),
        (-1, 90, False),
        (None, 90, False),
    ],
)
def test_renewal_window_boundaries(days, window, expected):
    assert renewal_window_match(days, window) is expected


@pytest.mark.unit
def test_windows_are_the_documented_set():
    assert RENEWAL_WINDOWS == (90, 60, 30, 14, 7)


@pytest.mark.unit
@pytest.mark.parametrize("window", [90, 60, 30, 14, 7])
def test_in_window_includes_today_through_n_days(window):
    def check(days: int) -> bool:
        return in_renewal_window(
            renewal_date=TODAY + timedelta(days=days),
            within_days=window,
            today=TODAY,
            license_model="PER_USER",
            billing_cycle="ANNUAL",
        )

    assert check(0) is True
    assert check(window) is True
    assert check(window + 1) is False


@pytest.mark.unit
def test_day_91_is_outside_the_90_day_window_and_negative_days_are_not_upcoming():
    kwargs = dict(
        within_days=90,
        today=TODAY,
        license_model="PER_USER",
        billing_cycle="ANNUAL",
    )
    assert in_renewal_window(renewal_date=TODAY + timedelta(days=91), **kwargs) is False
    # Past, auto-renew off: overdue shows on the list; it is not "upcoming".
    overdue = in_renewal_window(renewal_date=TODAY - timedelta(days=3), auto_renew=False, **kwargs)
    assert overdue is True
    view = _status(renewal_date=TODAY - timedelta(days=3))
    assert view.renewal_state == "OVERDUE"


@pytest.mark.unit
def test_awaiting_confirmation_is_listed_but_can_be_filtered_out():
    kwargs = dict(
        renewal_date=TODAY - timedelta(days=5),
        within_days=30,
        today=TODAY,
        auto_renew=True,
        license_model="PER_USER",
        billing_cycle="ANNUAL",
    )
    assert in_renewal_window(**kwargs) is True
    assert in_renewal_window(include_awaiting=False, **kwargs) is False


@pytest.mark.unit
def test_cancelled_and_archived_never_appear_in_renewal_windows():
    for stored in ("CANCELLED", "ARCHIVED"):
        assert (
            in_renewal_window(
                renewal_date=TODAY + timedelta(days=3),
                within_days=30,
                today=TODAY,
                stored_status=stored,
                license_model="PER_USER",
                billing_cycle="ANNUAL",
            )
            is False
        )


@pytest.mark.unit
def test_upcoming_inside_a_window_warns_and_missing_price_warns():
    soon = _status(renewal_date=TODAY + timedelta(days=20))
    assert soon.health_level == "warning"
    far = _status(renewal_date=TODAY + timedelta(days=300))
    assert far.health_level is None
    unpriced = _status(renewal_date=TODAY + timedelta(days=300), period_cost=None)
    assert unpriced.health_level == "warning"
    assert "Missing price" in unpriced.health_reasons
