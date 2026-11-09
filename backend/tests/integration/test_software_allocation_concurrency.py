"""Two sessions competing for the last seat of a finite subscription.

The subscription row is locked before the open quantity is summed, so the second
writer waits for the first commit, sees the seat taken, and is refused with a 400.
"""

from __future__ import annotations

import threading
import time
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import func

from app.models.software import SoftwareAllocation
from app.schemas.software import AllocationCreate, AllocationReassign
from app.services import software_allocations
from tests.conftest import TestingSessionLocal

ACTOR = "Admin User"


def _employee_body(employee_id: int) -> AllocationCreate:
    return AllocationCreate(target_type="EMPLOYEE", employee_id=employee_id)


def _open_quantity(subscription_id: int) -> int:
    session = TestingSessionLocal()
    try:
        return int(
            session.query(func.coalesce(func.sum(SoftwareAllocation.quantity), 0))
            .filter(
                SoftwareAllocation.subscription_id == subscription_id,
                SoftwareAllocation.revoked_at.is_(None),
            )
            .scalar()
        )
    finally:
        session.close()


def _run(results: list, key: str, barrier: threading.Barrier | None, action) -> None:
    session = TestingSessionLocal()
    try:
        if barrier is not None:
            barrier.wait(timeout=10)
        try:
            results.append((key, "ok", action(session)))
        except HTTPException as exc:
            results.append((key, exc.status_code, exc.detail))
    finally:
        session.close()


@pytest.fixture
def one_seat_left(db, make_subscription, employee_a, employee_b, employee_c):
    sub = make_subscription(seat_count=2, unit_price=Decimal("10.00"))
    software_allocations.allocate(
        db, sub.id, AllocationCreate(target_type="DEPARTMENT", department="Ops", quantity=1), ACTOR
    )
    db.expire_all()
    return sub


@pytest.mark.integration
def test_second_writer_waits_for_the_lock_then_is_refused(
    db, one_seat_left, employee_a, employee_b
):
    sub_id = one_seat_left.id
    holder = TestingSessionLocal()
    results: list = []
    try:
        # Session A takes the subscription lock the way every allocation action does.
        subscription = software_allocations.lock_subscription(holder, sub_id)
        assert software_allocations.open_allocation_quantity(holder, sub_id) == 1

        blocked = threading.Thread(
            target=_run,
            args=(
                results,
                "B",
                None,
                lambda s: software_allocations.allocate(s, sub_id, _employee_body(employee_b.id), ACTOR),
            ),
        )
        blocked.start()
        time.sleep(0.7)
        assert blocked.is_alive(), "second writer must wait for the subscription lock"
        assert results == []

        # A uses the last seat and commits.
        holder.add(
            SoftwareAllocation(
                subscription_id=subscription.id,
                target_type="EMPLOYEE",
                employee_id=employee_a.id,
                quantity=1,
            )
        )
        holder.commit()
        blocked.join(timeout=15)
        assert not blocked.is_alive()
    finally:
        holder.rollback()
        holder.close()

    assert len(results) == 1
    key, outcome, detail = results[0]
    assert (key, outcome) == ("B", 400)
    assert "Not enough seats" in detail
    assert _open_quantity(sub_id) == 2


@pytest.mark.integration
@pytest.mark.parametrize("attempt", range(3))
def test_two_simultaneous_allocations_for_one_seat_one_wins(
    db, one_seat_left, employee_a, employee_b, attempt
):
    sub_id = one_seat_left.id
    barrier = threading.Barrier(2)
    results: list = []
    threads = [
        threading.Thread(
            target=_run,
            args=(
                results,
                name,
                barrier,
                lambda s, emp=emp: software_allocations.allocate(s, sub_id, _employee_body(emp.id), ACTOR),
            ),
        )
        for name, emp in (("A", employee_a), ("B", employee_b))
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
        assert not thread.is_alive()

    outcomes = sorted(str(outcome) for _, outcome, _ in results)
    assert outcomes == ["400", "ok"], results
    refused = next(detail for _, outcome, detail in results if outcome == 400)
    assert "Not enough seats" in refused
    assert _open_quantity(sub_id) == 2  # equals seat_count, never more


@pytest.mark.integration
def test_unlimited_plan_accepts_concurrent_allocations(db, make_subscription, employee_a, employee_b):
    sub = make_subscription(
        license_model="ORGANIZATION", seat_count=None, unit_price=None, period_cost=Decimal("100.00")
    )
    barrier = threading.Barrier(2)
    results: list = []
    threads = [
        threading.Thread(
            target=_run,
            args=(
                results,
                emp.employee_code,
                barrier,
                lambda s, emp=emp: software_allocations.allocate(s, sub.id, _employee_body(emp.id), ACTOR),
            ),
        )
        for emp in (employee_a, employee_b)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert sorted(str(outcome) for _, outcome, _ in results) == ["ok", "ok"]
    assert _open_quantity(sub.id) == 2


@pytest.mark.integration
def test_reassign_does_not_free_the_seat_for_a_competing_allocation(
    db, make_subscription, employee_a, employee_b, employee_c
):
    sub = make_subscription(seat_count=1, unit_price=Decimal("10.00"))
    first = software_allocations.allocate(db, sub.id, _employee_body(employee_a.id), ACTOR)
    sub_id, first_id = sub.id, first.id
    results: list = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_run,
            args=(
                results,
                "reassign",
                barrier,
                lambda s: software_allocations.reassign(
                    s,
                    sub_id,
                    AllocationReassign(
                        allocation_id=first_id, target_type="EMPLOYEE", employee_id=employee_b.id
                    ),
                    ACTOR,
                ),
            ),
        ),
        threading.Thread(
            target=_run,
            args=(
                results,
                "assign",
                barrier,
                lambda s: software_allocations.allocate(s, sub_id, _employee_body(employee_c.id), ACTOR),
            ),
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
        assert not thread.is_alive()

    outcomes = {key: outcome for key, outcome, _ in results}
    assert outcomes == {"reassign": "ok", "assign": 400}, results
    assert _open_quantity(sub_id) == 1
    session = TestingSessionLocal()
    try:
        holders = [
            row.employee_id
            for row in session.query(SoftwareAllocation).filter(
                SoftwareAllocation.subscription_id == sub_id, SoftwareAllocation.revoked_at.is_(None)
            )
        ]
    finally:
        session.close()
    assert holders == [employee_b.id]


@pytest.mark.integration
def test_double_revoke_race_revokes_once(db, make_subscription, employee_a):
    sub = make_subscription(seat_count=1, unit_price=Decimal("10.00"))
    row = software_allocations.allocate(db, sub.id, _employee_body(employee_a.id), ACTOR)
    sub_id, row_id = sub.id, row.id
    from app.schemas.software import AllocationRevoke

    barrier = threading.Barrier(2)
    results: list = []
    threads = [
        threading.Thread(
            target=_run,
            args=(
                results,
                name,
                barrier,
                lambda s: software_allocations.revoke(
                    s, sub_id, AllocationRevoke(allocation_id=row_id), ACTOR
                ),
            ),
        )
        for name in ("one", "two")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert sorted(str(outcome) for _, outcome, _ in results) == ["400", "ok"]
    assert _open_quantity(sub_id) == 0
