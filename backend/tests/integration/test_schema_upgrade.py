"""Startup schema patches can be applied more than once."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schema_upgrade import apply_pending_schema
from tests.conftest import engine


@pytest.mark.integration
def test_pending_schema_adds_lifecycle_columns_and_can_run_again(db: Session):
    db.execute(text("ALTER TABLE asset_types DROP COLUMN IF EXISTS useful_life_years"))
    db.execute(text("ALTER TABLE assets DROP COLUMN IF EXISTS first_active_date"))
    db.execute(text("ALTER TABLE assets DROP COLUMN IF EXISTS in_service_date"))
    db.execute(text("ALTER TABLE assets DROP COLUMN IF EXISTS manufacturing_date"))
    db.commit()

    first = apply_pending_schema(engine)
    second = apply_pending_schema(engine)

    names = {
        row[0]
        for row in db.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND ("
                "(table_name = 'asset_types' AND column_name = 'useful_life_years') OR "
                "(table_name = 'assets' AND column_name IN "
                "('first_active_date', 'in_service_date', 'manufacturing_date'))"
                ")"
            )
        )
    }
    assert names == {
        "useful_life_years",
        "first_active_date",
        "in_service_date",
        "manufacturing_date",
    }
    assert first == second
    assert "add_asset_lifecycle.sql" in second


@pytest.mark.integration
def test_default_useful_life_patch_fills_empty_types_once(db: Session):
    apply_pending_schema(engine)
    db.execute(text("DELETE FROM data_patches WHERE name = 'default_useful_life_v1'"))
    db.execute(
        text(
            "INSERT INTO asset_types (code, name, is_active, useful_life_years) VALUES "
            "('LAPTOP', 'Laptop', TRUE, NULL), "
            "('MONITOR', 'monitor', TRUE, 9.50), "
            "('OTHER', 'Other', TRUE, NULL)"
        )
    )
    db.commit()

    apply_pending_schema(engine)

    def life() -> dict:
        return {
            code: years
            for code, years in db.execute(
                text("SELECT code, useful_life_years FROM asset_types ORDER BY code")
            )
        }

    assert life() == {"LAPTOP": Decimal("5.00"), "MONITOR": Decimal("9.50"), "OTHER": None}

    # An admin clears the value later. Startup must not fill it again.
    db.execute(text("UPDATE asset_types SET useful_life_years = NULL WHERE code = 'LAPTOP'"))
    db.commit()
    apply_pending_schema(engine)

    assert life()["LAPTOP"] is None
