"""Reusable asset and asset-type fixtures."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetAssignment, AssetSpecification, AssetType
from app.models.employee import Employee
from app.models.vendor import Vendor
from app.services.history import append_history


@pytest.fixture
def asset_type_laptop(db: Session) -> AssetType:
    atype = AssetType(code="CPU", name="CPU", is_active=True)
    db.add(atype)
    db.commit()
    db.refresh(atype)
    return atype


@pytest.fixture
def asset_type_monitor(db: Session) -> AssetType:
    atype = AssetType(code="MONITOR", name="monitor", is_active=True)
    db.add(atype)
    db.commit()
    db.refresh(atype)
    return atype


@pytest.fixture
def asset_type_mouse(db: Session) -> AssetType:
    atype = AssetType(code="MOUSE", name="mouse", is_active=True)
    db.add(atype)
    db.commit()
    db.refresh(atype)
    return atype


@pytest.fixture
def asset_type_other(db: Session) -> AssetType:
    atype = AssetType(code="OTHER", name="Other", is_active=True)
    db.add(atype)
    db.commit()
    db.refresh(atype)
    return atype


def _make_asset(
    db: Session,
    *,
    asset_type: AssetType,
    vendor: Vendor | None,
    brand: str,
    model: str,
    serial: str,
    code: str,
    status: str = "AVAILABLE",
    with_specs: bool = False,
) -> Asset:
    asset = Asset(
        asset_code=code,
        asset_type_id=asset_type.id,
        vendor_id=vendor.id if vendor else None,
        brand=brand,
        model=model,
        serial_number=serial,
        purchase_date=date(2025, 1, 10),
        purchase_cost=Decimal("50000.00"),
        received_date=date(2025, 1, 15),
        location="Mumbai Office",
        status=status,
        condition="Refurbished",
    )
    db.add(asset)
    db.flush()
    if with_specs:
        db.add(
            AssetSpecification(
                asset_id=asset.id,
                processor="Intel Core i5",
                ram="16 GB",
                ram_type="DDR4",
                storage="512 GB",
                storage_type="SSD",
                generation="13th Gen",
                operating_system="Windows 11",
            )
        )
    append_history(
        db,
        asset_id=asset.id,
        action="ADDED_TO_INVENTORY",
        description="Added to available inventory",
        performed_by="Admin User",
    )
    db.commit()
    db.refresh(asset)
    return asset


@pytest.fixture
def available_asset(
    db: Session, asset_type_laptop: AssetType, vendor_a: Vendor
) -> Asset:
    return _make_asset(
        db,
        asset_type=asset_type_laptop,
        vendor=vendor_a,
        brand="Dell",
        model="Latitude 5440",
        serial="SN-AVAILABLE-001",
        code="AST-CPU-00001",
        status="AVAILABLE",
        with_specs=True,
    )


@pytest.fixture
def laptop_asset(
    db: Session, asset_type_laptop: AssetType, vendor_a: Vendor
) -> Asset:
    return _make_asset(
        db,
        asset_type=asset_type_laptop,
        vendor=vendor_a,
        brand="HP",
        model="EliteBook 840",
        serial="SN-LAPTOP-001",
        code="AST-CPU-00002",
        status="AVAILABLE",
        with_specs=True,
    )


@pytest.fixture
def monitor_asset(
    db: Session, asset_type_monitor: AssetType, vendor_a: Vendor
) -> Asset:
    return _make_asset(
        db,
        asset_type=asset_type_monitor,
        vendor=vendor_a,
        brand="Dell",
        model='24" Monitor',
        serial="SN-MONITOR-001",
        code="AST-MONITOR-00001",
        status="AVAILABLE",
    )


@pytest.fixture
def mouse_asset(db: Session, asset_type_mouse: AssetType, vendor_b: Vendor) -> Asset:
    return _make_asset(
        db,
        asset_type=asset_type_mouse,
        vendor=vendor_b,
        brand="Logitech",
        model="M331",
        serial="SN-MOUSE-001",
        code="AST-MOUSE-00001",
        status="AVAILABLE",
    )


@pytest.fixture
def assigned_asset(
    db: Session,
    available_asset: Asset,
    employee_a: Employee,
) -> Asset:
    asn = AssetAssignment(
        assignment_code="ASN-00001",
        asset_id=available_asset.id,
        employee_id=employee_a.id,
        assigned_date=date(2025, 2, 1),
        assigned_by="Admin User",
        condition="Refurbished",
        remarks="Initial assignment",
    )
    available_asset.status = "ASSIGNED"
    db.add(asn)
    append_history(
        db,
        asset_id=available_asset.id,
        action="ASSIGNED",
        description=f"Assigned to {employee_a.name} ({employee_a.employee_code})",
        performed_by="Admin User",
        to_employee_id=employee_a.id,
        event_date=date(2025, 2, 1),
    )
    db.commit()
    db.refresh(available_asset)
    return available_asset


@pytest.fixture
def under_repair_asset(
    db: Session, laptop_asset: Asset
) -> Asset:
    laptop_asset.status = "UNDER_REPAIR"
    append_history(
        db,
        asset_id=laptop_asset.id,
        action="SENT_FOR_REPAIR",
        description="Sent for repair: screen flicker",
        performed_by="Admin User",
        event_date=date(2025, 3, 1),
    )
    db.commit()
    db.refresh(laptop_asset)
    return laptop_asset


@pytest.fixture
def dumped_asset(db: Session, mouse_asset: Asset) -> Asset:
    mouse_asset.status = "DUMPED"
    mouse_asset.dumped_at = date(2025, 4, 1)
    mouse_asset.dump_reason = "Beyond repair"
    append_history(
        db,
        asset_id=mouse_asset.id,
        action="DUMPED",
        description="Asset dumped. Reason: Beyond repair",
        performed_by="Admin User",
        event_date=date(2025, 4, 1),
    )
    db.commit()
    db.refresh(mouse_asset)
    return mouse_asset
