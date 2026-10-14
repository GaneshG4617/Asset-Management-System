"""New asset types must not store a useful life they will ignore."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.seed import _new_asset_type


@pytest.mark.unit
def test_untracked_types_do_not_receive_a_useful_life():
    charge = _new_asset_type("CHARGE", "CHARGE")
    supply = _new_asset_type("PSU", "PSU")
    laptop = _new_asset_type("LAPTOP", "Laptop")
    assert charge.track_lifecycle is False
    assert charge.useful_life_years is None
    assert supply.track_lifecycle is False
    assert supply.useful_life_years is None
    assert laptop.track_lifecycle is True
    assert laptop.useful_life_years == Decimal("5.00")
