"""Reusable vendor fixtures."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.models.vendor import Vendor


@pytest.fixture
def vendor_a(db: Session) -> Vendor:
    vendor = Vendor(
        vendor_code="VEN-001",
        name="Vendor A",
        contact_person="Contact A",
        email="vendora@example.com",
        phone="9000000001",
        address="Mumbai",
        gst_number="27AAAAA0000A1Z5",
        status="Active",
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


@pytest.fixture
def vendor_b(db: Session) -> Vendor:
    vendor = Vendor(
        vendor_code="VEN-002",
        name="Vendor B",
        contact_person="Contact B",
        email="vendorb@example.com",
        phone="9000000002",
        address="Pune",
        status="Active",
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


@pytest.fixture
def inactive_vendor(db: Session) -> Vendor:
    vendor = Vendor(
        vendor_code="VEN-999",
        name="Inactive Vendor",
        contact_person="Contact X",
        email="inactive.vendor@example.com",
        status="Inactive",
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor
