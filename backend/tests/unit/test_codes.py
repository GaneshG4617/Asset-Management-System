"""Unit tests covering code generation helpers used by assets."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.models.asset import AssetType
from app.services.codes import (
    code_from_type_name,
    next_asset_code,
    next_assignment_code,
    next_employee_code,
    next_vendor_code,
    resolve_or_create_asset_type,
)


@pytest.mark.unit
def test_next_employee_code_increments(db: Session, employee_a):
    code = next_employee_code(db)
    assert code.startswith("EMP")
    assert code == "EMP00002"


@pytest.mark.unit
def test_next_vendor_code_increments(db: Session, vendor_a):
    assert next_vendor_code(db) == "VEN-002"


@pytest.mark.unit
def test_next_asset_code_uses_type_prefix(db: Session, asset_type_laptop: AssetType):
    code = next_asset_code(db, asset_type_laptop)
    assert code == "AST-CPU-00001"


@pytest.mark.unit
def test_next_assignment_code(db: Session):
    assert next_assignment_code(db) == "ASN-00001"


@pytest.mark.unit
def test_resolve_or_create_asset_type_creates_new(db: Session):
    created = resolve_or_create_asset_type(db, "Laptop Dock")
    assert created.name == "Laptop Dock"
    assert created.code.startswith("LAPTOP")
    db.commit()

    again = resolve_or_create_asset_type(db, "laptop dock")
    assert again.id == created.id


@pytest.mark.unit
def test_code_from_type_name():
    assert code_from_type_name("Hard Disk") == "HARDDISK"
    assert code_from_type_name("A") == "AX"
