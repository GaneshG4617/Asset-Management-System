"""Renewal service: term rows, cost-change rows, history, and rollback."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.software import (
    SoftwareCostChange,
    SoftwareHistory,
    SoftwareRenewalTerm,
    SoftwareSubscription,
)
from app.schemas.software import RenewRequest
from app.services import software as software_service
from tests.conftest import TestingSessionLocal

ACTOR = "Admin User"


def _renew(db: Session, sub_id: int, **overrides) -> SoftwareSubscription:
    values = dict(new_start_date=date(2027, 1, 1), new_renewal_date=date(2028, 1, 1))
    values.update(overrides)
    return software_service.renew_subscription(db, sub_id, RenewRequest(**values), ACTOR)


def _rows(model, sub_id: int):
    other = TestingSessionLocal()
    try:
        return other.query(model).filter(model.subscription_id == sub_id).order_by(model.id).all()
    finally:
        other.close()


def _stored(sub_id: int) -> SoftwareSubscription:
    other = TestingSessionLocal()
    try:
        sub = other.query(SoftwareSubscription).filter(SoftwareSubscription.id == sub_id).one()
        other.expunge(sub)
        return sub
    finally:
        other.close()


@pytest.mark.unit
def test_renewal_with_a_price_change_writes_term_cost_change_and_history(db, make_subscription):
    sub = make_subscription()
    assert sub.period_cost == Decimal("50.00")

    renewed = _renew(db, sub.id, unit_price=Decimal("12.00"), plan_name="Team Plus")

    assert renewed.start_date == date(2027, 1, 1)
    assert renewed.renewal_date == date(2028, 1, 1)
    assert renewed.unit_price == Decimal("12.00")
    assert renewed.period_cost == Decimal("60.00")
    assert renewed.plan_name == "Team Plus"

    terms = _rows(SoftwareRenewalTerm, sub.id)
    assert len(terms) == 1
    term = terms[0]
    assert (term.previous_plan_name, term.new_plan_name) == ("Team", "Team Plus")
    assert (term.previous_start_date, term.new_start_date) == (date(2026, 1, 1), date(2027, 1, 1))
    assert (term.previous_renewal_date, term.new_renewal_date) == (date(2027, 1, 1), date(2028, 1, 1))
    assert (term.previous_period_cost, term.new_period_cost) == (Decimal("50.00"), Decimal("60.00"))
    assert (term.previous_unit_price, term.new_unit_price) == (Decimal("10.00"), Decimal("12.00"))
    assert term.currency == "INR"
    assert term.performed_by == ACTOR

    costs = _rows(SoftwareCostChange, sub.id)
    assert len(costs) == 1
    assert costs[0].source == "RENEWAL"
    assert costs[0].renewal_term_id == term.id
    assert costs[0].previous_period_cost == Decimal("50.00")
    assert costs[0].new_period_cost == Decimal("60.00")

    history = _rows(SoftwareHistory, sub.id)
    assert [h.action for h in history] == ["SUBSCRIBED", "RENEWED"]
    assert history[-1].metadata_json["renewal_term_id"] == term.id
    assert history[-1].metadata_json["cost_changed"] is True


@pytest.mark.unit
def test_renewal_without_a_price_change_writes_term_and_history_only(db, make_subscription):
    sub = make_subscription()

    _renew(db, sub.id)

    assert len(_rows(SoftwareRenewalTerm, sub.id)) == 1
    assert _rows(SoftwareCostChange, sub.id) == []
    actions = [h.action for h in _rows(SoftwareHistory, sub.id)]
    assert actions == ["SUBSCRIBED", "RENEWED"]
    stored = _stored(sub.id)
    assert stored.start_date == date(2027, 1, 1)
    assert stored.period_cost == Decimal("50.00")


@pytest.mark.unit
def test_two_renewals_keep_both_previous_terms(db, make_subscription):
    sub = make_subscription()

    _renew(db, sub.id, unit_price=Decimal("11.00"))
    _renew(
        db,
        sub.id,
        new_start_date=date(2028, 1, 1),
        new_renewal_date=date(2029, 1, 1),
        unit_price=Decimal("13.00"),
    )

    first, second = _rows(SoftwareRenewalTerm, sub.id)
    assert (first.previous_start_date, first.new_start_date) == (date(2026, 1, 1), date(2027, 1, 1))
    assert (second.previous_start_date, second.new_start_date) == (date(2027, 1, 1), date(2028, 1, 1))
    assert first.new_period_cost == Decimal("55.00")
    assert second.previous_period_cost == Decimal("55.00")
    assert second.new_period_cost == Decimal("65.00")
    costs = _rows(SoftwareCostChange, sub.id)
    assert [c.renewal_term_id for c in costs] == [first.id, second.id]
    stored = _stored(sub.id)
    assert stored.start_date == date(2028, 1, 1)
    assert stored.renewal_date == date(2029, 1, 1)


@pytest.mark.unit
def test_failure_after_the_term_insert_rolls_everything_back(db, make_subscription, monkeypatch):
    sub = make_subscription()
    sub_id = sub.id

    def boom(*args, **kwargs):
        raise RuntimeError("history write failed")

    monkeypatch.setattr(software_service, "append_software_history", boom)

    with pytest.raises(RuntimeError, match="history write failed"):
        _renew(db, sub_id, unit_price=Decimal("20.00"))

    assert _rows(SoftwareRenewalTerm, sub_id) == []
    assert _rows(SoftwareCostChange, sub_id) == []
    assert [h.action for h in _rows(SoftwareHistory, sub_id)] == ["SUBSCRIBED"]
    stored = _stored(sub_id)
    assert stored.start_date == date(2026, 1, 1)
    assert stored.renewal_date == date(2027, 1, 1)
    assert stored.unit_price == Decimal("10.00")
    assert stored.period_cost == Decimal("50.00")
    assert stored.status == "ACTIVE"


@pytest.mark.unit
def test_failure_at_commit_leaves_the_old_term(db, make_subscription, monkeypatch):
    sub = make_subscription()
    sub_id = sub.id
    real_commit = db.commit

    def failing_commit():
        raise RuntimeError("commit failed")

    monkeypatch.setattr(db, "commit", failing_commit)
    with pytest.raises(RuntimeError, match="commit failed"):
        _renew(db, sub_id, unit_price=Decimal("20.00"))
    monkeypatch.setattr(db, "commit", real_commit)

    assert _rows(SoftwareRenewalTerm, sub_id) == []
    assert _rows(SoftwareCostChange, sub_id) == []
    assert [h.action for h in _rows(SoftwareHistory, sub_id)] == ["SUBSCRIBED"]
    stored = _stored(sub_id)
    assert stored.start_date == date(2026, 1, 1)
    assert stored.period_cost == Decimal("50.00")
    # The session is usable again afterwards.
    renewed = _renew(db, sub_id)
    assert renewed.start_date == date(2027, 1, 1)


@pytest.mark.unit
@pytest.mark.parametrize("status", ["CANCELLED", "SUSPENDED", "ARCHIVED"])
def test_renewal_is_rejected_for_terminal_stored_statuses(db, make_subscription, status):
    sub = make_subscription(status=status)

    with pytest.raises(HTTPException) as raised:
        _renew(db, sub.id)

    assert raised.value.status_code == 400
    assert _rows(SoftwareRenewalTerm, sub.id) == []


@pytest.mark.unit
@pytest.mark.parametrize("status", ["ACTIVE", "TRIAL", "PENDING", "RENEWING", "EXPIRED"])
def test_renewal_is_allowed_for_open_stored_statuses(db, make_subscription, status):
    sub = make_subscription(status=status, trial_end_date=date(2026, 2, 1) if status == "TRIAL" else None)

    renewed = _renew(db, sub.id)

    assert renewed.status == "ACTIVE"
    assert renewed.trial_end_date is None
    assert len(_rows(SoftwareRenewalTerm, sub.id)) == 1


@pytest.mark.unit
def test_one_time_and_perpetual_purchases_do_not_renew(db, make_subscription):
    one_time = make_subscription(
        plan_name="Lifetime pack",
        billing_cycle="ONE_TIME",
        renewal_date=None,
    )
    perpetual = make_subscription(
        plan_name="Perpetual",
        license_model="PERPETUAL",
        billing_cycle="ANNUAL",
        renewal_date=None,
    )
    for sub in (one_time, perpetual):
        with pytest.raises(HTTPException) as raised:
            _renew(db, sub.id)
        assert raised.value.status_code == 400
        assert "Edit the subscription" in raised.value.detail
        assert _rows(SoftwareRenewalTerm, sub.id) == []


@pytest.mark.unit
def test_renewal_dates_are_validated(db, make_subscription):
    sub = make_subscription()

    with pytest.raises(HTTPException, match="after the new start date"):
        _renew(db, sub.id, new_start_date=date(2027, 1, 1), new_renewal_date=date(2027, 1, 1))
    with pytest.raises(HTTPException, match="after the new start date"):
        _renew(db, sub.id, new_start_date=date(2027, 1, 1), new_renewal_date=date(2026, 12, 1))
    with pytest.raises(HTTPException, match="before the previous start date"):
        _renew(db, sub.id, new_start_date=date(2025, 12, 1), new_renewal_date=date(2027, 1, 1))
    assert _rows(SoftwareRenewalTerm, sub.id) == []


@pytest.mark.unit
def test_overlap_and_gap_between_terms_are_both_allowed(db, make_subscription):
    sub = make_subscription()
    # Overlap: the new term starts before the old one ends.
    _renew(db, sub.id, new_start_date=date(2026, 12, 1), new_renewal_date=date(2027, 12, 1))
    # Gap: the next term starts months after the last one ended.
    _renew(db, sub.id, new_start_date=date(2028, 6, 1), new_renewal_date=date(2029, 6, 1))
    assert len(_rows(SoftwareRenewalTerm, sub.id)) == 2


@pytest.mark.unit
def test_renewal_cannot_drop_seats_below_the_allocated_quantity(db, make_subscription):
    from app.schemas.software import AllocationCreate
    from app.services import software_allocations

    sub = make_subscription(seat_count=2, unit_price=Decimal("10.00"))
    software_allocations.allocate(
        db, sub.id, AllocationCreate(target_type="ORGANIZATION", quantity=2), ACTOR
    )

    with pytest.raises(HTTPException, match="Seat count cannot be lower"):
        _renew(db, sub.id, seat_count=1)
    assert _rows(SoftwareRenewalTerm, sub.id) == []


@pytest.mark.unit
def test_renewal_rejects_secret_looking_references(db, make_subscription):
    sub = make_subscription()

    with pytest.raises(HTTPException, match="secret"):
        _renew(db, sub.id, contract_reference="sk-live-abcdefgh12345678")
    assert _rows(SoftwareRenewalTerm, sub.id) == []


@pytest.mark.unit
def test_renewal_can_change_the_billing_cycle_and_records_it(db, make_subscription):
    sub = make_subscription(
        billing_cycle="MONTHLY",
        renewal_date=date(2026, 2, 1),
        seat_count=None,
        unit_price=None,
        period_cost=Decimal("100.00"),
    )

    _renew(
        db,
        sub.id,
        new_start_date=date(2026, 2, 1),
        new_renewal_date=date(2027, 2, 1),
        billing_cycle="ANNUAL",
        period_cost=Decimal("1000.00"),
    )

    term = _rows(SoftwareRenewalTerm, sub.id)[0]
    assert (term.previous_billing_cycle, term.new_billing_cycle) == ("MONTHLY", "ANNUAL")
    costs = _rows(SoftwareCostChange, sub.id)
    assert len(costs) == 1
    assert costs[0].previous_billing_cycle == "MONTHLY"
    assert costs[0].new_billing_cycle == "ANNUAL"
