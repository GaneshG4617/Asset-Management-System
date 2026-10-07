"""SQL patch splitting used before startup seed."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.schema_upgrade import PATCH_FILES, SQL_DIR, sql_statements


@pytest.mark.unit
def test_lifecycle_patch_keeps_the_constraint_block_together():
    script = (SQL_DIR / "add_asset_lifecycle.sql").read_text(encoding="utf-8")
    statements = sql_statements(script)
    joined = "\n".join(statements)

    assert any("useful_life_years" in statement for statement in statements)
    assert any("first_active_date" in statement for statement in statements)
    assert any("in_service_date" in statement for statement in statements)
    assert any("manufacturing_date" in statement for statement in statements)
    assert sum("DO $$" in statement for statement in statements) == 1
    assert "ck_asset_types_useful_life" in joined


@pytest.mark.unit
def test_transaction_wrappers_are_not_executed_as_statements():
    script = (SQL_DIR / "add_team_assignments.sql").read_text(encoding="utf-8")
    statements = [item.upper() for item in sql_statements(script)]

    assert "BEGIN" not in statements
    assert "COMMIT" not in statements
    assert any("ASSIGNMENT_KIND" in statement for statement in statements)


@pytest.mark.unit
def test_every_startup_patch_file_exists():
    for name in PATCH_FILES:
        path = Path(SQL_DIR / name)
        assert path.is_file()
        assert sql_statements(path.read_text(encoding="utf-8"))


@pytest.mark.unit
def test_default_useful_life_patch_keeps_the_guarded_block_together():
    script = (SQL_DIR / "default_useful_life.sql").read_text(encoding="utf-8")
    statements = sql_statements(script)

    assert "default_useful_life.sql" in PATCH_FILES
    assert sum("DO $$" in statement for statement in statements) == 1
    block = next(statement for statement in statements if "DO $$" in statement)
    assert "useful_life_years IS NULL" in block
    assert "INSERT INTO data_patches" in block


@pytest.mark.unit
def test_default_useful_life_patch_matches_the_seed_defaults():
    import re

    from app.seed import DEFAULT_USEFUL_LIFE_YEARS

    script = (SQL_DIR / "default_useful_life.sql").read_text(encoding="utf-8")
    pairs = {
        code: Decimal(years)
        for code, years in re.findall(r"\('([A-Z0-9]+)',\s*([0-9.]+)\)", script)
    }
    assert pairs == DEFAULT_USEFUL_LIFE_YEARS


@pytest.mark.unit
def test_seed_gives_new_hardware_types_a_default_useful_life():
    from app.seed import _new_asset_type

    assert _new_asset_type("LAPTOP", "Laptop").useful_life_years == Decimal("5.00")
    assert _new_asset_type("MONITOR", "monitor").useful_life_years == Decimal("7.00")
    assert _new_asset_type("VGA", "VGA CABLE").useful_life_years is None

