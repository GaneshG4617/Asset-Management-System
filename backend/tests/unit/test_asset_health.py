"""Unit tests for the rule-based asset health assessment."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.services.asset_health import assess_asset_health

TODAY = date(2026, 6, 1)
PURCHASE = Decimal("80000.00")
ACTIVE_EXPIRY = date(2027, 6, 1)


def _assess(**overrides):
    values = {
        "asset_id": 7,
        "purchase_cost": PURCHASE,
        "warranty_expiry": ACTIVE_EXPIRY,
        "repair_count": 0,
        "repair_cost": Decimal("0.00"),
        "today": TODAY,
    }
    values.update(overrides)
    return assess_asset_health(**values)


@pytest.mark.unit
def test_healthy_when_warranty_is_active_and_repairs_are_light():
    result = _assess(repair_count=1, repair_cost=Decimal("2000.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.indicators == []
    assert result.summary == "No significant health issues detected."
    assert result.warranty_status == "ACTIVE"
    assert result.repair_count == 1
    assert result.repair_cost == Decimal("2000.00")


@pytest.mark.unit
def test_attention_when_three_repairs_stay_under_the_cost_threshold():
    result = _assess(repair_count=3, repair_cost=Decimal("10000.00"))

    assert result.status == "ATTENTION"
    assert result.reasons == ["3 completed repairs recorded"]
    assert result.indicators[0].rule == "repair_count"
    assert result.indicators[0].level == "ATTENTION"
    assert result.warranty_status == "ACTIVE"


@pytest.mark.unit
def test_four_repairs_are_attention_and_five_are_critical():
    attention = _assess(repair_count=4, repair_cost=Decimal("1000.00"))
    critical = _assess(repair_count=5, repair_cost=Decimal("1000.00"))

    assert attention.status == "ATTENTION"
    assert attention.reasons == ["4 completed repairs recorded"]
    assert critical.status == "CRITICAL"
    assert critical.reasons == ["5 completed repairs recorded"]


@pytest.mark.unit
def test_two_repairs_do_not_raise_a_repair_warning():
    result = _assess(repair_count=2, repair_cost=Decimal("1000.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []


@pytest.mark.unit
def test_critical_when_warranty_repairs_and_cost_all_fail():
    result = _assess(
        warranty_expiry=date(2026, 1, 1),
        repair_count=5,
        repair_cost=Decimal("45000.00"),
    )

    assert result.status == "CRITICAL"
    assert result.reasons == [
        "5 completed repairs recorded",
        "Repair cost is 56.3% of purchase cost",
    ]
    assert [item.level for item in result.indicators] == ["CRITICAL", "CRITICAL"]
    assert result.warranty_status == "EXPIRED"
    assert "warranty" not in {item.rule for item in result.indicators}


@pytest.mark.unit
def test_worst_level_wins_while_every_reason_is_kept():
    result = _assess(
        warranty_expiry=date(2026, 5, 1),
        repair_count=4,
        repair_cost=Decimal("32000.00"),
    )

    assert result.status == "ATTENTION"
    assert result.reasons == [
        "4 completed repairs recorded",
        "Repair cost is 40% of purchase cost",
    ]
    assert result.warranty_status == "EXPIRED"
    assert [item.level for item in result.indicators] == ["ATTENTION", "ATTENTION"]


@pytest.mark.unit
def test_warranty_expiring_within_30_days_stays_healthy():
    result = _assess(warranty_expiry=date(2026, 6, 21))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.warranty_status == "EXPIRING_SOON"
    assert result.warranty_note == "Expires in 20 days"
    assert result.warranty_days_remaining == 20


@pytest.mark.unit
def test_warranty_expiring_today_stays_healthy():
    result = _assess(warranty_expiry=TODAY)

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.warranty_note == "Expires today"
    assert result.warranty_status == "EXPIRING_SOON"


@pytest.mark.unit
def test_missing_purchase_cost_skips_the_cost_rule():
    result = _assess(purchase_cost=None, repair_count=1, repair_cost=Decimal("10000.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.purchase_cost is None
    assert result.repair_cost == Decimal("10000.00")


@pytest.mark.unit
def test_zero_purchase_cost_does_not_divide():
    result = _assess(purchase_cost=Decimal("0.00"), repair_count=1, repair_cost=Decimal("10000.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []


@pytest.mark.unit
def test_unknown_repair_cost_does_not_invent_a_percentage():
    result = _assess(repair_count=1, repair_cost=None)

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.repair_cost is None


@pytest.mark.unit
def test_no_repairs_have_no_repair_warning():
    result = _assess(repair_count=0, repair_cost=Decimal("0.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.repair_count == 0
    assert result.repair_cost == Decimal("0.00")


@pytest.mark.unit
def test_missing_repair_cost_with_no_rows_is_reported_as_zero():
    result = _assess(repair_count=0, repair_cost=None)

    assert result.repair_count == 0
    assert result.repair_cost == Decimal("0.00")
    assert result.status == "HEALTHY"


@pytest.mark.unit
def test_missing_warranty_is_not_treated_as_critical():
    result = _assess(warranty_expiry=None, repair_count=0, repair_cost=Decimal("0.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.warranty_status == "NONE"


@pytest.mark.unit
def test_cost_thresholds_are_strictly_greater_than():
    at_25 = _assess(repair_count=1, repair_cost=Decimal("20000.00"))
    just_over_25 = _assess(repair_count=1, repair_cost=Decimal("20000.01"))
    at_50 = _assess(repair_count=1, repair_cost=Decimal("40000.00"))
    just_over_50 = _assess(repair_count=1, repair_cost=Decimal("40000.01"))

    assert at_25.status == "HEALTHY"
    assert at_25.reasons == []
    assert just_over_25.status == "ATTENTION"
    assert just_over_25.reasons == ["Repair cost is 25% of purchase cost"]
    assert at_50.status == "ATTENTION"
    assert at_50.reasons == ["Repair cost is 50% of purchase cost"]
    assert just_over_50.status == "CRITICAL"
    assert len(just_over_50.reasons) == 1
    assert just_over_50.indicators[0].rule == "repair_cost"


@pytest.mark.unit
def test_cost_above_half_does_not_also_add_the_attention_cost_reason():
    result = _assess(repair_count=1, repair_cost=Decimal("45000.00"))

    assert result.status == "CRITICAL"
    assert result.reasons == ["Repair cost is 56.3% of purchase cost"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("days", "warranty"),
    [
        (31, "ACTIVE"),
        (30, "EXPIRING_SOON"),
        (29, "EXPIRING_SOON"),
        (1, "EXPIRING_SOON"),
        (0, "EXPIRING_SOON"),
        (-1, "EXPIRED"),
    ],
)
def test_warranty_day_boundaries_do_not_change_health(days: int, warranty: str):
    result = _assess(warranty_expiry=date.fromordinal(TODAY.toordinal() + days))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.indicators == []
    assert result.warranty_status == warranty
    if warranty == "EXPIRING_SOON":
        assert result.warranty_note
    else:
        assert result.warranty_note is None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("count", "status"),
    [
        (0, "HEALTHY"),
        (1, "HEALTHY"),
        (2, "HEALTHY"),
        (3, "ATTENTION"),
        (4, "ATTENTION"),
        (5, "CRITICAL"),
        (6, "CRITICAL"),
    ],
)
def test_completed_repair_count_boundaries(count: int, status: str):
    result = _assess(repair_count=count, repair_cost=Decimal("1000.00"))

    assert result.status == status
    if status == "HEALTHY":
        assert result.reasons == []
    else:
        assert result.reasons == [f"{count} completed repairs recorded"]
        assert result.indicators[0].rule == "repair_count"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("repair_cost", "status"),
    [
        (Decimal("19992.00"), "HEALTHY"),  # 24.99% of 80,000
        (Decimal("20000.00"), "HEALTHY"),  # 25% is not above the threshold
        (Decimal("20008.00"), "ATTENTION"),  # 25.01%
        (Decimal("39992.00"), "ATTENTION"),  # 49.99%
        (Decimal("40000.00"), "ATTENTION"),  # 50% is not above the critical threshold
        (Decimal("40008.00"), "CRITICAL"),  # 50.01%
    ],
)
def test_repair_cost_percent_boundaries(repair_cost: Decimal, status: str):
    result = _assess(repair_count=1, repair_cost=repair_cost)

    assert result.status == status
    if status == "HEALTHY":
        assert result.reasons == []
    else:
        assert result.indicators[0].rule == "repair_cost"
        assert result.indicators[0].level == status


@pytest.mark.unit
@pytest.mark.parametrize("purchase_cost", [None, Decimal("0.00"), Decimal("80000.00")])
def test_purchase_cost_presence_does_not_divide_by_zero(purchase_cost: Decimal | None):
    result = _assess(purchase_cost=purchase_cost, repair_count=1, repair_cost=Decimal("10000.00"))

    assert result.repair_cost == Decimal("10000.00")
    if purchase_cost is None or purchase_cost == 0:
        assert result.status == "HEALTHY"
        assert result.reasons == []
    else:
        assert result.status == "HEALTHY"


@pytest.mark.unit
def test_expired_warranty_with_two_repairs_stays_healthy():
    result = _assess(warranty_expiry=date(2026, 5, 31), repair_count=2, repair_cost=Decimal("1000.00"))

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.warranty_status == "EXPIRED"


@pytest.mark.unit
def test_expired_warranty_with_three_repairs_is_attention_from_repairs_only():
    result = _assess(warranty_expiry=date(2026, 5, 31), repair_count=3, repair_cost=Decimal("1000.00"))

    assert result.status == "ATTENTION"
    assert result.reasons == ["3 completed repairs recorded"]
    assert result.warranty_status == "EXPIRED"


@pytest.mark.unit
def test_active_warranty_with_five_repairs_is_critical():
    result = _assess(repair_count=5, repair_cost=Decimal("1000.00"))

    assert result.warranty_status == "ACTIVE"
    assert result.status == "CRITICAL"
    assert result.reasons == ["5 completed repairs recorded"]


@pytest.mark.unit
def test_active_warranty_with_high_repair_cost_is_critical():
    result = _assess(repair_count=1, repair_cost=Decimal("40008.00"))

    assert result.warranty_status == "ACTIVE"
    assert result.status == "CRITICAL"
    assert result.indicators[0].rule == "repair_cost"


@pytest.mark.unit
@pytest.mark.parametrize("condition", ["New", "Refurbished", "Fair"])
def test_normal_conditions_do_not_reduce_health(condition: str):
    result = _assess(condition=condition, status="ASSIGNED")

    assert result.status == "HEALTHY"
    assert result.reasons == []


@pytest.mark.unit
def test_damaged_condition_is_attention():
    result = _assess(condition="Damaged", status="AVAILABLE")

    assert result.status == "ATTENTION"
    assert result.reasons == ["Asset condition is Damaged"]


@pytest.mark.unit
def test_under_repair_is_attention():
    result = _assess(condition="Fair", status="UNDER_REPAIR")

    assert result.status == "ATTENTION"
    assert result.reasons == ["Asset is currently under repair"]


@pytest.mark.unit
def test_damaged_and_under_repair_keep_both_reasons():
    result = _assess(condition="Damaged", status="UNDER_REPAIR")

    assert result.status == "ATTENTION"
    assert result.reasons == [
        "Asset condition is Damaged",
        "Asset is currently under repair",
    ]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("condition", "message"),
    [
        ("Beyond Repair", "Asset is marked Beyond Repair"),
        ("Obsolete", "Asset is marked Obsolete"),
    ],
)
def test_unrecoverable_conditions_are_critical(condition: str, message: str):
    result = _assess(condition=condition, status="AVAILABLE")

    assert result.status == "CRITICAL"
    assert result.reasons == [message]


@pytest.mark.unit
def test_assigned_and_available_do_not_reduce_health():
    assigned = _assess(condition="Fair", status="ASSIGNED")
    available = _assess(condition="Fair", status="AVAILABLE")

    assert assigned.status == "HEALTHY"
    assert available.status == "HEALTHY"


@pytest.mark.unit
def test_five_completed_repairs_are_critical_below_the_cost_line():
    result = _assess(
        condition="Fair",
        status="ASSIGNED",
        repair_count=5,
        repair_cost=Decimal("10000.00"),
    )

    assert result.status == "CRITICAL"
    assert result.reasons == ["5 completed repairs recorded"]


@pytest.mark.unit
def test_three_completed_repairs_are_attention_below_the_cost_line():
    result = _assess(
        condition="Fair",
        repair_count=3,
        repair_cost=Decimal("5000.00"),
    )

    assert result.status == "ATTENTION"
    assert result.reasons == ["3 completed repairs recorded"]


@pytest.mark.unit
def test_repair_cost_of_30_percent_is_attention():
    result = _assess(condition="Fair", repair_count=1, repair_cost=Decimal("24000.00"))

    assert result.status == "ATTENTION"
    assert result.reasons == ["Repair cost is 30% of purchase cost"]


@pytest.mark.unit
def test_repair_cost_of_55_percent_is_critical():
    result = _assess(condition="Fair", repair_count=1, repair_cost=Decimal("44000.00"))

    assert result.status == "CRITICAL"
    assert result.reasons == ["Repair cost is 55% of purchase cost"]


@pytest.mark.unit
def test_expired_warranty_alone_stays_healthy():
    result = _assess(
        condition="Fair",
        status="ASSIGNED",
        repair_count=0,
        repair_cost=Decimal("0.00"),
        warranty_expiry=date(2026, 5, 1),
    )

    assert result.status == "HEALTHY"
    assert result.reasons == []
    assert result.summary == "No significant health issues detected."
    assert result.warranty_status == "EXPIRED"


@pytest.mark.unit
def test_damaged_with_repairs_cost_and_expired_warranty_stays_attention():
    result = _assess(
        condition="Damaged",
        repair_count=3,
        repair_cost=Decimal("24000.00"),
        warranty_expiry=date(2026, 5, 1),
    )

    assert result.status == "ATTENTION"
    assert result.reasons == [
        "Asset condition is Damaged",
        "3 completed repairs recorded",
        "Repair cost is 30% of purchase cost",
    ]
    assert result.warranty_status == "EXPIRED"


@pytest.mark.unit
def test_damaged_with_five_repairs_and_high_cost_is_critical():
    result = _assess(
        condition="Damaged",
        status="UNDER_REPAIR",
        repair_count=5,
        repair_cost=Decimal("44000.00"),
        warranty_expiry=date(2026, 5, 1),
    )

    assert result.status == "CRITICAL"
    assert result.reasons == [
        "Asset condition is Damaged",
        "Asset is currently under repair",
        "5 completed repairs recorded",
        "Repair cost is 55% of purchase cost",
    ]
    assert result.warranty_status == "EXPIRED"
    assert all(item.rule != "warranty" for item in result.indicators)
