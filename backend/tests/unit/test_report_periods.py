"""Unit tests for report period date ranges."""

from datetime import date

import pytest

from app.routers.reports import period_start


@pytest.mark.unit
def test_period_start_calendar_ranges():
    today = date(2026, 8, 18)
    assert period_start("all", today) is None
    assert period_start("daily", today) == date(2026, 8, 18)
    assert period_start("weekly", today) == date(2026, 8, 17)
    assert period_start("monthly", today) == date(2026, 8, 1)
    assert period_start("yearly", today) == date(2026, 1, 1)
