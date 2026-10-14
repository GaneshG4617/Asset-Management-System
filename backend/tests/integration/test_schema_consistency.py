"""The real database rules: row locks during actions, one open assignment, and models
that match schema.sql.

A fresh install is built from schema.sql plus the startup patches. The tests use the
Python models, so this file checks the two never drift apart.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table)
from app.core.config import get_settings
from app.core.database import Base
from app.models.asset import Asset, AssetAssignment
from app.models.employee import Employee
from app.schema_upgrade import apply_pending_schema
from app.services import lifecycle
from tests.conftest import TestingSessionLocal

SCHEMA_DB = "asset_tracking_schema_check"
SCHEMA_SQL = Path(__file__).resolve().parents[2] / "schema.sql"


def _url(database: str) -> URL:
    s = get_settings()
    return URL.create(
        "postgresql+psycopg2",
        username=s.db_user,
        password=s.db_password,
        host=s.db_host,
        port=s.db_port,
        database=database,
    )


@pytest.mark.integration
def test_an_action_locks_the_asset_until_it_commits(db: Session, available_asset: Asset):
    lifecycle._get_asset(db, available_asset.id)  # what every lifecycle action does first

    other = TestingSessionLocal()
    try:
        with pytest.raises(OperationalError, match="could not obtain lock"):
            other.execute(
                text("SELECT id FROM assets WHERE id = :id FOR UPDATE NOWAIT"), {"id": available_asset.id}
            )
        other.rollback()
        db.rollback()  # the first action ends; the row is free again
        assert other.execute(
            text("SELECT id FROM assets WHERE id = :id FOR UPDATE NOWAIT"), {"id": available_asset.id}
        ).scalar() == available_asset.id
    finally:
        other.rollback()
        other.close()


@pytest.mark.integration
def test_database_allows_only_one_open_assignment_per_asset(
    db: Session, available_asset: Asset, employee_a: Employee, employee_b: Employee
):
    for n, emp in enumerate((employee_a, employee_b), start=1):
        db.add(
            AssetAssignment(
                assignment_code=f"ASN-9000{n}",
                asset_id=available_asset.id,
                assignment_kind="employee",
                employee_id=emp.id,
                assigned_date=date(2025, 7, 1),
            )
        )
        if n == 1:
            db.commit()
    with pytest.raises(IntegrityError, match="uq_asset_assignments_one_active"):
        db.commit()
    db.rollback()


@pytest.fixture
def schema_sql_engine():
    """A disposable database built the way a fresh install is: schema.sql, then startup patches."""
    admin = create_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{SCHEMA_DB}"'))
        conn.execute(text(f'CREATE DATABASE "{SCHEMA_DB}"'))
    engine = create_engine(_url(SCHEMA_DB))
    try:
        raw = engine.raw_connection()
        try:
            raw.autocommit = True
            raw.cursor().execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        finally:
            raw.close()
        apply_pending_schema(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{SCHEMA_DB}"'))
        admin.dispose()


@pytest.mark.integration
def test_models_match_a_fresh_install(schema_sql_engine):
    inspector = inspect(schema_sql_engine)
    tables = set(inspector.get_table_names())
    problems: list[str] = []
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            problems.append(f"table {table.name} is in the models but not in schema.sql")
            continue
        columns = {c["name"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in columns:
                problems.append(f"column {table.name}.{column.name} is in the models but not in schema.sql")
    assert problems == []

    indexes = {ix["name"]: ix for ix in inspector.get_indexes("asset_assignments")}
    assert indexes["uq_asset_assignments_one_active"]["unique"]
