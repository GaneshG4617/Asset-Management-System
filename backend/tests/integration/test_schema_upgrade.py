"""Startup schema patches can be applied more than once."""

from __future__ import annotations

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
