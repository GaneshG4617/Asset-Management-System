"""Unit tests for warranty expiry and status helpers."""

from __future__ import annotations

from datetime import date

import pytest

from app.services.warranty import compute_warranty_expiry, warranty_days_remaining, warranty_status


@pytest.mark.unit
def test_expiry_is_one_year_after_purchase():
    assert compute_warranty_expiry(date(2025, 1, 10), 12) == date(2026, 1, 10)


@pytest.mark.unit
def test_expiry_handles_month_end():
    assert compute_warranty_expiry(date(2024, 1, 31), 1) == date(2024, 2, 29)


@pytest.mark.unit
def test_expiry_none_without_purchase_date():
    assert compute_warranty_expiry(None, 12) is None


@pytest.mark.unit
def test_expiry_none_without_period():
    assert compute_warranty_expiry(date(2025, 1, 10), None) is None


@pytest.mark.unit
def test_status_none_without_expiry():
    assert warranty_status(None) == "NONE"


@pytest.mark.unit
def test_status_active():
    assert warranty_status(date(2026, 6, 1), today=date(2026, 1, 1)) == "ACTIVE"


@pytest.mark.unit
def test_status_expiring_soon():
    assert warranty_status(date(2026, 1, 20), today=date(2026, 1, 1)) == "EXPIRING_SOON"


@pytest.mark.unit
def test_status_expired():
    assert warranty_status(date(2025, 12, 31), today=date(2026, 1, 1)) == "EXPIRED"


@pytest.mark.unit
def test_days_remaining_uses_the_given_date():
    assert warranty_days_remaining(date(2028, 4, 10), today=date(2026, 9, 28)) == 560


@pytest.mark.unit
def test_days_remaining_is_zero_on_expiry_day():
    assert warranty_days_remaining(date(2026, 9, 28), today=date(2026, 9, 28)) == 0


@pytest.mark.unit
def test_days_remaining_is_negative_after_expiry():
    assert warranty_days_remaining(date(2026, 9, 25), today=date(2026, 9, 28)) == -3


@pytest.mark.unit
def test_days_remaining_missing_or_invalid_expiry():
    assert warranty_days_remaining(None) is None
    assert warranty_days_remaining("2028-04-10") is None  # type: ignore[arg-type]
