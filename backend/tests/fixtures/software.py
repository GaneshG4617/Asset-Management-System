"""Reusable software fixtures."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.models.software import SoftwareProduct, SoftwareSubscription
from app.models.vendor import Vendor
from app.schemas.software import ProductCreate, SubscriptionCreate
from app.services import software as software_service


@pytest.fixture
def software_product(db: Session, vendor_a: Vendor) -> SoftwareProduct:
    return software_service.create_product(
        db,
        ProductCreate(name="Figma", vendor_id=vendor_a.id, category="Design", department="Design"),
        "Admin User",
    )


def subscription_payload(**overrides) -> SubscriptionCreate:
    values = dict(
        plan_name="Team",
        license_model="PER_USER",
        billing_cycle="ANNUAL",
        currency="INR",
        seat_count=5,
        unit_price=Decimal("10.00"),
        start_date=date(2026, 1, 1),
        renewal_date=date(2027, 1, 1),
        auto_renew=False,
        status="ACTIVE",
    )
    values.update(overrides)
    return SubscriptionCreate(**values)


@pytest.fixture
def make_subscription(db: Session, software_product: SoftwareProduct):
    def factory(**overrides) -> SoftwareSubscription:
        return software_service.create_subscription(
            db, software_product.id, subscription_payload(**overrides), "Admin User"
        )

    return factory
