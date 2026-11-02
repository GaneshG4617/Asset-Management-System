"""Alembic lifecycle revision against a disposable PostgreSQL database.

The configured application database is never used. Historical revisions before
e8c1a4f2b7d9 assume objects created outside Alembic, so the repair tests start
from the parent revision observed in production.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings

BACKEND = Path(__file__).resolve().parents[2]
MIGRATION_DB = "asset_tracking_migration_test"
PARENT = "d3e9a5b2c7f4"
# The lifecycle revision these tests cover. Later revisions are tested on their own.
HEAD = "e8c1a4f2b7d9"


def _scrub(output: str) -> str:
    password = get_settings().db_password
    if password:
        output = output.replace(password, "***")
    return output


def _admin_engine() -> Engine:
    settings = get_settings()
    if settings.db_name == MIGRATION_DB:
        raise RuntimeError("Refusing to use the application database for migration tests")
    url = URL.create(
        "postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database="postgres",
    )
    return create_engine(url, pool_pre_ping=True, isolation_level="AUTOCOMMIT")


def _migration_engine() -> Engine:
    settings = get_settings()
    url = URL.create(
        "postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=MIGRATION_DB,
    )
    return create_engine(url, pool_pre_ping=True)


def _alembic(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DB_NAME"] = MIGRATION_DB
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    completed.stdout = _scrub(completed.stdout)
    completed.stderr = _scrub(completed.stderr)
    return completed


def _assert_upgraded(completed: subprocess.CompletedProcess[str]) -> None:
    assert completed.returncode == 0, completed.stderr[-2500:]


@pytest.fixture(scope="module")
def migration_engine() -> Engine:
    admin = _admin_engine()
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {MIGRATION_DB} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {MIGRATION_DB}"))
    admin.dispose()
    engine = _migration_engine()
    yield engine
    engine.dispose()
    admin = _admin_engine()
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {MIGRATION_DB} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture(autouse=True)
def _empty_schema(migration_engine: Engine):
    with migration_engine.connect() as conn:
        current = conn.execute(text("SELECT current_database()")).scalar()
    if current != MIGRATION_DB:
        raise RuntimeError(f"Refusing to reset database {current}")
    with migration_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    yield


def _parent_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE asset_types (
                    id SERIAL PRIMARY KEY,
                    code VARCHAR(20) NOT NULL UNIQUE,
                    name VARCHAR(100) NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE assets (
                    id SERIAL PRIMARY KEY,
                    asset_code VARCHAR(50) NOT NULL,
                    asset_type_id INTEGER NOT NULL REFERENCES asset_types (id),
                    brand VARCHAR(100) NOT NULL,
                    model VARCHAR(100) NOT NULL,
                    serial_number VARCHAR(100) NOT NULL UNIQUE,
                    status VARCHAR(50) NOT NULL,
                    condition VARCHAR(50) NOT NULL
                )
                """
            )
        )
        conn.execute(
            text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        )
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:version)"),
            {"version": PARENT},
        )


def _versions(engine: Engine) -> list[str]:
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
        ).scalar()
        if not exists:
            return []
        return list(conn.execute(text("SELECT version_num FROM alembic_version ORDER BY 1")).scalars())


def _columns(engine: Engine) -> set[tuple[str, str]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND (
                    (table_name = 'asset_types' AND column_name = 'useful_life_years')
                    OR (table_name = 'assets' AND column_name IN
                        ('first_active_date', 'in_service_date', 'manufacturing_date'))
                  )
                """
            )
        )
        return {(row.table_name, row.column_name) for row in rows}


def _add_life_column(engine: Engine, definition: str = "NUMERIC(5, 2) NULL") -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql(f"ALTER TABLE asset_types ADD COLUMN useful_life_years {definition}")


def _add_expected_constraint(engine: Engine, name: str = "ck_asset_types_useful_life") -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql(
            f"""
            ALTER TABLE asset_types ADD CONSTRAINT {name}
            CHECK (useful_life_years IS NULL OR useful_life_years > 0)
            """
        )


def _add_dates(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE assets ADD COLUMN first_active_date DATE NULL")
        conn.exec_driver_sql("ALTER TABLE assets ADD COLUMN in_service_date DATE NULL")
        conn.exec_driver_sql("ALTER TABLE assets ADD COLUMN manufacturing_date DATE NULL")


def _insert_type(engine: Engine, code: str, name: str, life: str | None = None) -> int:
    with engine.begin() as conn:
        type_id = conn.execute(
            text("INSERT INTO asset_types (code, name) VALUES (:code, :name) RETURNING id"),
            {"code": code, "name": name},
        ).scalar()
        if life is not None or _has_life(conn):
            if life is not None:
                conn.execute(
                    text("UPDATE asset_types SET useful_life_years = :life WHERE id = :id"),
                    {"life": life, "id": type_id},
                )
        return int(type_id)


def _has_life(conn) -> bool:
    return (
        conn.execute(
            text(
                """
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'asset_types'
                  AND column_name = 'useful_life_years'
                """
            )
        ).first()
        is not None
    )


def _insert_asset(engine: Engine, type_id: int, serial: str = "SN-KEEP") -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                text(
                    """
                    INSERT INTO assets (
                        asset_code, asset_type_id, brand, model, serial_number, status, condition
                    ) VALUES (
                        :code, :type_id, 'Dell', 'Latitude', :serial, 'AVAILABLE', 'New'
                    ) RETURNING id
                    """
                ),
                {"code": f"AST-{serial}", "type_id": type_id, "serial": serial},
            ).scalar()
        )


@pytest.mark.integration
def test_empty_database_stops_before_the_lifecycle_revision(migration_engine: Engine):
    completed = _alembic("upgrade", HEAD)

    assert completed.returncode != 0
    assert "ck_users_role" in completed.stderr
    assert HEAD not in _versions(migration_engine)


@pytest.mark.integration
def test_parent_revision_without_lifecycle_fields_upgrades(migration_engine: Engine):
    _parent_schema(migration_engine)
    type_id = _insert_type(migration_engine, "LAPTOP", "Laptop")
    asset_id = _insert_asset(migration_engine, type_id)

    _assert_upgraded(_alembic("upgrade", HEAD))

    assert _versions(migration_engine) == [HEAD]
    assert _columns(migration_engine) == {
        ("asset_types", "useful_life_years"),
        ("assets", "first_active_date"),
        ("assets", "in_service_date"),
        ("assets", "manufacturing_date"),
    }
    with migration_engine.connect() as conn:
        life = conn.execute(
            text("SELECT useful_life_years FROM asset_types WHERE id = :id"),
            {"id": type_id},
        ).scalar()
        dates = conn.execute(
            text(
                """
                SELECT first_active_date, in_service_date, manufacturing_date, serial_number
                FROM assets WHERE id = :id
                """
            ),
            {"id": asset_id},
        ).one()
        definition = conn.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_asset_types_useful_life'")
        ).scalar()
    assert life is None
    assert dates.serial_number == "SN-KEEP"
    assert dates.first_active_date is None
    assert dates.in_service_date is None
    assert dates.manufacturing_date is None
    assert "useful_life_years IS NULL" in definition
    assert "> (0)" in definition or "> 0" in definition

    with migration_engine.begin() as conn:
        conn.execute(text("UPDATE asset_types SET useful_life_years = NULL WHERE id = :id"), {"id": type_id})
        conn.execute(text("UPDATE asset_types SET useful_life_years = 3.25 WHERE id = :id"), {"id": type_id})
    for rejected in ("0", "-1"):
        with pytest.raises(IntegrityError):
            with migration_engine.begin() as conn:
                conn.execute(
                    text("UPDATE asset_types SET useful_life_years = :life WHERE id = :id"),
                    {"life": rejected, "id": type_id},
                )
    with migration_engine.connect() as conn:
        kept = conn.execute(
            text("SELECT useful_life_years FROM asset_types WHERE id = :id"),
            {"id": type_id},
        ).scalar()
    assert kept == Decimal("3.25")


@pytest.mark.integration
def test_existing_production_shape_is_recognized_and_preserved(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    _add_expected_constraint(migration_engine)
    _add_dates(migration_engine)
    kept_id = _insert_type(migration_engine, "LAPTOP", "Laptop", "5.00")
    empty_id = _insert_type(migration_engine, "VGA", "VGA CABLE")
    asset_id = _insert_asset(migration_engine, kept_id)
    with migration_engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE assets
                SET first_active_date = DATE '2020-06-01',
                    manufacturing_date = DATE '2014-01-01'
                WHERE id = :id
                """
            ),
            {"id": asset_id},
        )

    _assert_upgraded(_alembic("upgrade", HEAD))

    assert _versions(migration_engine) == [HEAD]
    with migration_engine.connect() as conn:
        lives = dict(
            conn.execute(text("SELECT code, useful_life_years FROM asset_types ORDER BY code")).all()
        )
        row = conn.execute(
            text(
                """
                SELECT first_active_date, in_service_date, manufacturing_date
                FROM assets WHERE id = :id
                """
            ),
            {"id": asset_id},
        ).one()
        checks = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM pg_constraint
                WHERE conrelid = 'asset_types'::regclass AND conname = 'ck_asset_types_useful_life'
                """
            )
        ).scalar()
    assert lives == {"LAPTOP": Decimal("5.00"), "VGA": None}
    assert empty_id > 0
    assert row.first_active_date == date(2020, 6, 1)
    assert row.in_service_date is None
    assert row.manufacturing_date == date(2014, 1, 1)
    assert checks == 1


@pytest.mark.integration
def test_partial_lifecycle_schema_is_completed(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    _add_expected_constraint(migration_engine)
    type_id = _insert_type(migration_engine, "LAPTOP", "Laptop", "4.50")

    _assert_upgraded(_alembic("upgrade", HEAD))

    assert _columns(migration_engine) == {
        ("asset_types", "useful_life_years"),
        ("assets", "first_active_date"),
        ("assets", "in_service_date"),
        ("assets", "manufacturing_date"),
    }
    with migration_engine.connect() as conn:
        life = conn.execute(
            text("SELECT useful_life_years FROM asset_types WHERE id = :id"),
            {"id": type_id},
        ).scalar()
        dates = conn.execute(
            text("SELECT first_active_date, in_service_date, manufacturing_date FROM assets")
        ).all()
    assert life == Decimal("4.50")
    assert dates == []


@pytest.mark.integration
def test_incompatible_partial_schema_is_left_unchanged(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine, "INTEGER NULL")
    type_id = _insert_type(migration_engine, "LAPTOP", "Laptop", "5")
    _insert_asset(migration_engine, type_id, "SN-PARTIAL")

    completed = _alembic("upgrade", HEAD)

    assert completed.returncode != 0
    assert "Lifecycle schema mismatch" in completed.stderr
    assert "no schema changes were made" in completed.stderr
    assert _versions(migration_engine) == [PARENT]
    assert _columns(migration_engine) == {("asset_types", "useful_life_years")}
    with migration_engine.connect() as conn:
        data_type = conn.execute(
            text(
                """
                SELECT data_type FROM information_schema.columns
                WHERE table_name = 'asset_types' AND column_name = 'useful_life_years'
                """
            )
        ).scalar()
        serial = conn.execute(text("SELECT serial_number FROM assets")).scalar()
    assert data_type == "integer"
    assert serial == "SN-PARTIAL"


@pytest.mark.integration
def test_missing_check_is_created_for_valid_rows(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    _add_dates(migration_engine)
    kept = _insert_type(migration_engine, "LAPTOP", "Laptop", "5.00")
    empty = _insert_type(migration_engine, "VGA", "VGA CABLE")

    _assert_upgraded(_alembic("upgrade", HEAD))

    with migration_engine.begin() as conn:
        conn.execute(text("UPDATE asset_types SET useful_life_years = NULL WHERE id = :id"), {"id": empty})
    with pytest.raises(IntegrityError):
        with migration_engine.begin() as conn:
            conn.execute(text("UPDATE asset_types SET useful_life_years = 0 WHERE id = :id"), {"id": kept})
    with migration_engine.connect() as conn:
        life = conn.execute(
            text("SELECT useful_life_years FROM asset_types WHERE id = :id"),
            {"id": kept},
        ).scalar()
    assert life == Decimal("5.00")
    assert _versions(migration_engine) == [HEAD]


@pytest.mark.integration
def test_equivalent_check_under_another_name_is_kept(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    _add_expected_constraint(migration_engine, "life_rule")
    _add_dates(migration_engine)

    _assert_upgraded(_alembic("upgrade", HEAD))

    with migration_engine.connect() as conn:
        names = list(
            conn.execute(
                text(
                    """
                    SELECT conname FROM pg_constraint
                    WHERE conrelid = 'asset_types'::regclass AND contype = 'c'
                    ORDER BY conname
                    """
                )
            ).scalars()
        )
    assert names == ["life_rule"]
    assert _versions(migration_engine) == [HEAD]


@pytest.mark.integration
def test_wrong_check_and_bad_values_are_reported_without_changes(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    with migration_engine.begin() as conn:
        conn.exec_driver_sql(
            """
            ALTER TABLE asset_types ADD CONSTRAINT ck_asset_types_useful_life
            CHECK (useful_life_years IS NULL OR useful_life_years >= 0)
            """
        )
    type_id = _insert_type(migration_engine, "VGA", "VGA CABLE", "0")

    completed = _alembic("upgrade", HEAD)

    assert completed.returncode != 0
    assert "ck_asset_types_useful_life" in completed.stderr
    assert _versions(migration_engine) == [PARENT]
    with migration_engine.connect() as conn:
        definition = conn.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_asset_types_useful_life'")
        ).scalar()
        life = conn.execute(
            text("SELECT useful_life_years FROM asset_types WHERE id = :id"),
            {"id": type_id},
        ).scalar()
    assert ">=" in definition
    assert life == Decimal("0")
    assert ("assets", "first_active_date") not in _columns(migration_engine)


@pytest.mark.integration
def test_nonpositive_values_block_the_missing_constraint(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    _add_dates(migration_engine)
    zero_id = _insert_type(migration_engine, "VGA", "VGA CABLE", "0")
    negative_id = _insert_type(migration_engine, "MOUSE", "mouse", "-2")

    completed = _alembic("upgrade", HEAD)

    assert completed.returncode != 0
    assert "no rows or schema objects were changed" in completed.stderr
    assert "VGA" in completed.stderr and "MOUSE" in completed.stderr
    assert _versions(migration_engine) == [PARENT]
    with migration_engine.connect() as conn:
        present = conn.execute(
            text("SELECT COUNT(*) FROM pg_constraint WHERE conname = 'ck_asset_types_useful_life'")
        ).scalar()
        values = dict(conn.execute(text("SELECT id, useful_life_years FROM asset_types")).all())
    assert present == 0
    assert values[zero_id] == Decimal("0")
    assert values[negative_id] == Decimal("-2")


@pytest.mark.integration
def test_not_null_or_default_column_is_rejected(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine, "NUMERIC(5, 2) NOT NULL DEFAULT 5")

    completed = _alembic("upgrade", HEAD)

    assert completed.returncode != 0
    assert "NOT NULL" in completed.stderr
    assert "default" in completed.stderr
    assert _versions(migration_engine) == [PARENT]
    assert ("assets", "manufacturing_date") not in _columns(migration_engine)


@pytest.mark.integration
def test_second_upgrade_does_not_change_schema_or_rows(migration_engine: Engine):
    _parent_schema(migration_engine)
    _add_life_column(migration_engine)
    _add_expected_constraint(migration_engine)
    _add_dates(migration_engine)
    type_id = _insert_type(migration_engine, "LAPTOP", "Laptop", "5.00")
    asset_id = _insert_asset(migration_engine, type_id)
    with migration_engine.begin() as conn:
        conn.execute(
            text("UPDATE assets SET manufacturing_date = DATE '2014-01-01' WHERE id = :id"),
            {"id": asset_id},
        )
    _assert_upgraded(_alembic("upgrade", HEAD))
    with migration_engine.connect() as conn:
        before = conn.execute(
            text(
                """
                SELECT column_name, data_type, numeric_precision, numeric_scale, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND column_name IN (
                    'useful_life_years', 'first_active_date', 'in_service_date', 'manufacturing_date'
                  )
                ORDER BY table_name, column_name
                """
            )
        ).all()
        constraint = conn.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_asset_types_useful_life'")
        ).scalar()
        stored = conn.execute(
            text(
                """
                SELECT useful_life_years, manufacturing_date
                FROM asset_types t JOIN assets a ON a.asset_type_id = t.id
                """
            )
        ).one()

    second = _alembic("upgrade", HEAD)
    _assert_upgraded(second)
    assert "Running upgrade" not in f"{second.stdout}\n{second.stderr}"
    assert _versions(migration_engine) == [HEAD]
    with migration_engine.connect() as conn:
        after = conn.execute(
            text(
                """
                SELECT column_name, data_type, numeric_precision, numeric_scale, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND column_name IN (
                    'useful_life_years', 'first_active_date', 'in_service_date', 'manufacturing_date'
                  )
                ORDER BY table_name, column_name
                """
            )
        ).all()
        constraint_after = conn.execute(
            text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_asset_types_useful_life'")
        ).scalar()
        stored_after = conn.execute(
            text(
                """
                SELECT useful_life_years, manufacturing_date
                FROM asset_types t JOIN assets a ON a.asset_type_id = t.id
                """
            )
        ).one()
    assert after == before
    assert constraint_after == constraint
    assert stored_after == stored


@pytest.mark.integration
def test_schema_sql_snapshot_upgrades_without_rewriting_rows(migration_engine: Engine):
    from app.schema_upgrade import sql_statements

    script = (BACKEND / "schema.sql").read_text(encoding="utf-8")
    with migration_engine.begin() as conn:
        for statement in sql_statements(script):
            conn.exec_driver_sql(statement)
        conn.execute(
            text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        )
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:version)"),
            {"version": PARENT},
        )
        type_id = conn.execute(text("SELECT id FROM asset_types WHERE code = 'LAPTOP'")).scalar()
        conn.execute(
            text("UPDATE asset_types SET useful_life_years = 5.00 WHERE id = :id"),
            {"id": type_id},
        )
        asset_id = conn.execute(
            text(
                """
                INSERT INTO assets (
                    asset_code, asset_type_id, brand, model, serial_number,
                    first_active_date, manufacturing_date
                ) VALUES (
                    'AST-LAP-00077', :type_id, 'Dell', 'Latitude', 'SN-SCHEMA',
                    DATE '2020-06-01', DATE '2014-01-01'
                ) RETURNING id
                """
            ),
            {"type_id": type_id},
        ).scalar()

    _assert_upgraded(_alembic("upgrade", HEAD))

    assert _versions(migration_engine) == [HEAD]
    with migration_engine.connect() as conn:
        life = conn.execute(
            text("SELECT useful_life_years FROM asset_types WHERE code = 'LAPTOP'")
        ).scalar()
        row = conn.execute(
            text(
                """
                SELECT serial_number, first_active_date, manufacturing_date, status, condition
                FROM assets WHERE id = :id
                """
            ),
            {"id": asset_id},
        ).one()
        type_count = conn.execute(text("SELECT COUNT(*) FROM asset_types")).scalar()
    assert life == Decimal("5.00")
    assert row.serial_number == "SN-SCHEMA"
    assert row.first_active_date == date(2020, 6, 1)
    assert row.manufacturing_date == date(2014, 1, 1)
    assert row.status == "AVAILABLE"
    # The row took the snapshot's column default, which is New since b5d2e8f1a3c6.
    assert row.condition == "New"
    assert type_count >= 40
