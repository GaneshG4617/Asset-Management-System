"""Alembic a7f3c9e1d2b5 and the revisions after it, on a disposable local database.

The parent schema is created as the tables that exist at e8c1a4f2b7d9, not by
taking the latest schema.sql and deleting the new columns.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database_safety import enforce_test_database

BACKEND = Path(__file__).resolve().parents[2]
DB = "asset_tracking_audit_migration_test"
PARENT = "e8c1a4f2b7d9"
AUDIT = "a7f3c9e1d2b5"
ONE_OPEN = "c4e8b1a2d7f6"
EMAILS = "d5a9c3e7b1f2"
SESSIONS = "f2a8c6b1e4d7"
OPTIONAL_SERIAL = "b5d2e8f1a3c6"

PARENT_SQL = """
CREATE TABLE asset_history (
    id SERIAL PRIMARY KEY,
    asset_id INTEGER NOT NULL,
    action VARCHAR(50) NOT NULL,
    description TEXT NOT NULL,
    performed_by VARCHAR(255)
);
CREATE TABLE asset_assignments (
    id SERIAL PRIMARY KEY,
    assignment_code VARCHAR(50) NOT NULL,
    asset_id INTEGER NOT NULL,
    assigned_date DATE NOT NULL,
    returned_date DATE
);
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE
);
CREATE TABLE employees (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE
);
CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
"""

# The assets columns b5d2e8f1a3c6 changes, as they are at f2a8c6b1e4d7.
ASSETS_SQL = """
CREATE TABLE assets (
    id SERIAL PRIMARY KEY,
    asset_code VARCHAR(50) NOT NULL UNIQUE,
    serial_number VARCHAR(100) NOT NULL,
    condition VARCHAR(50) NOT NULL DEFAULT 'Refurbished',
    CONSTRAINT uq_assets_serial UNIQUE (serial_number)
);
"""


def _url(database: str) -> URL:
    settings = get_settings()
    enforce_test_database(settings.db_host, settings.db_name)
    if settings.db_name == DB:
        raise RuntimeError("Refusing to use the application database for migration tests")
    return URL.create(
        "postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=database,
    )


def _alembic(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DB_NAME"] = DB
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    password = get_settings().db_password
    if password:
        result.stdout = result.stdout.replace(password, "***")
        result.stderr = result.stderr.replace(password, "***")
    return result


def _version(engine) -> str | None:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


@pytest.fixture
def migration_db():
    admin = create_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{DB}"'))
    engine = create_engine(_url(DB))
    try:
        with engine.begin() as conn:
            conn.execute(text(PARENT_SQL))
            conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:version)"), {"version": PARENT})
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)'))
        admin.dispose()


@pytest.mark.integration
def test_upgrade_from_parent_adds_audit_actor_and_accessories(migration_db):
    assert _version(migration_db) == PARENT
    first = _alembic("upgrade", AUDIT)
    assert first.returncode == 0, first.stderr
    inspector = inspect(migration_db)
    assert inspector.has_table("audit_events")
    history = {column["name"] for column in inspector.get_columns("asset_history")}
    assignments = {column["name"] for column in inspector.get_columns("asset_assignments")}
    assert "actor_email" in history
    assert "accessories" in assignments
    assert _version(migration_db) == AUDIT

    again = _alembic("upgrade", AUDIT)
    assert again.returncode == 0, again.stderr
    assert _version(migration_db) == AUDIT

    down = _alembic("downgrade", PARENT)
    assert down.returncode == 0, down.stderr
    assert _version(migration_db) == PARENT
    assert not inspect(migration_db).has_table("audit_events")


@pytest.mark.integration
def test_upgrade_stops_when_a_required_table_is_missing(migration_db):
    with migration_db.begin() as conn:
        conn.execute(text("DROP TABLE asset_history"))
    failed = _alembic("upgrade", AUDIT)
    assert failed.returncode != 0
    assert "asset_history" in failed.stderr
    assert _version(migration_db) == PARENT
    assert not inspect(migration_db).has_table("audit_events")


@pytest.mark.integration
def test_downgrade_refuses_to_delete_audit_rows(migration_db):
    assert _alembic("upgrade", AUDIT).returncode == 0
    with migration_db.begin() as conn:
        conn.execute(text("INSERT INTO audit_events (action) VALUES ('LOGIN_FAILED')"))
    failed = _alembic("downgrade", PARENT)
    assert failed.returncode != 0
    assert "audit_events" in failed.stderr
    assert _version(migration_db) == AUDIT
    with migration_db.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM audit_events")).scalar() == 1


@pytest.mark.integration
def test_one_open_assignment_index_refuses_duplicates_then_applies(migration_db):
    assert _alembic("upgrade", AUDIT).returncode == 0
    with migration_db.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO asset_assignments (assignment_code, asset_id, assigned_date)
                VALUES ('ASN-1', 1, DATE '2026-01-01'), ('ASN-2', 1, DATE '2026-01-02')
                """
            )
        )
    failed = _alembic("upgrade", ONE_OPEN)
    assert failed.returncode != 0
    assert "asset 1" in failed.stderr
    assert _version(migration_db) == AUDIT
    with migration_db.begin() as conn:
        conn.execute(text("UPDATE asset_assignments SET returned_date = assigned_date WHERE assignment_code = 'ASN-1'"))
    applied = _alembic("upgrade", ONE_OPEN)
    assert applied.returncode == 0, applied.stderr
    assert _version(migration_db) == ONE_OPEN
    names = {index["name"] for index in inspect(migration_db).get_indexes("asset_assignments")}
    assert "uq_asset_assignments_one_active" in names


@pytest.mark.integration
def test_lowercase_email_migration_stops_on_case_duplicates(migration_db):
    assert _alembic("upgrade", ONE_OPEN).returncode == 0
    with migration_db.begin() as conn:
        conn.execute(text("INSERT INTO users (email) VALUES ('A@example.com'), ('a@example.com')"))
    failed = _alembic("upgrade", EMAILS)
    assert failed.returncode != 0
    assert "a@example.com" in failed.stderr
    assert _version(migration_db) == ONE_OPEN
    with migration_db.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE email = 'A@example.com'"))
        conn.execute(text("INSERT INTO users (email) VALUES ('Mixed@Example.com')"))
        conn.execute(text("INSERT INTO employees (email) VALUES ('Person@Example.com')"))
    applied = _alembic("upgrade", EMAILS)
    assert applied.returncode == 0, applied.stderr
    assert _version(migration_db) == EMAILS
    with migration_db.connect() as conn:
        emails = set(conn.execute(text("SELECT email FROM users")).scalars())
        people = set(conn.execute(text("SELECT email FROM employees")).scalars())
    assert emails == {"a@example.com", "mixed@example.com"}
    assert people == {"person@example.com"}


@pytest.mark.integration
def test_session_table_upgrade_and_downgrade(migration_db):
    assert _alembic("upgrade", EMAILS).returncode == 0
    created = _alembic("upgrade", SESSIONS)
    assert created.returncode == 0, created.stderr
    assert _version(migration_db) == SESSIONS
    assert inspect(migration_db).has_table("user_sessions")
    with migration_db.begin() as conn:
        conn.execute(text("INSERT INTO users (email) VALUES ('session@example.com')"))
        user_id = conn.execute(text("SELECT id FROM users WHERE email = 'session@example.com'")).scalar()
        conn.execute(
            text(
                """
                INSERT INTO user_sessions (id, user_id, token_version, last_activity_at, absolute_expires_at)
                VALUES (gen_random_uuid(), :user_id, 0, NOW(), NOW() + INTERVAL '8 hours')
                """
            ),
            {"user_id": user_id},
        )
    removed = _alembic("downgrade", EMAILS)
    assert removed.returncode == 0, removed.stderr
    assert _version(migration_db) == EMAILS
    assert not inspect(migration_db).has_table("user_sessions")
    with migration_db.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar() == 1


@pytest.mark.integration
def test_session_upgrade_stops_when_users_is_missing(migration_db):
    assert _alembic("upgrade", EMAILS).returncode == 0
    with migration_db.begin() as conn:
        conn.execute(text("DROP TABLE users"))
    failed = _alembic("upgrade", SESSIONS)
    assert failed.returncode != 0
    assert "users" in failed.stderr
    assert _version(migration_db) == EMAILS
    assert not inspect(migration_db).has_table("user_sessions")


@pytest.mark.integration
def test_optional_serial_and_new_default_upgrade_and_downgrade(migration_db):
    assert _alembic("upgrade", SESSIONS).returncode == 0
    with migration_db.begin() as conn:
        conn.execute(text(ASSETS_SQL))
        conn.execute(text("INSERT INTO assets (asset_code, serial_number) VALUES ('AST-OLD-1', 'SN-OLD')"))

    upgraded = _alembic("upgrade", OPTIONAL_SERIAL)
    assert upgraded.returncode == 0, upgraded.stderr
    assert _version(migration_db) == OPTIONAL_SERIAL
    with migration_db.begin() as conn:
        conn.execute(text("INSERT INTO assets (asset_code) VALUES ('AST-NEW-1'), ('AST-NEW-2')"))
        rows = {
            row.asset_code: (row.serial_number, row.condition)
            for row in conn.execute(text("SELECT asset_code, serial_number, condition FROM assets"))
        }
    # Existing rows keep their condition; many rows may wait for a serial; real serials stay unique.
    assert rows == {
        "AST-OLD-1": ("SN-OLD", "Refurbished"),
        "AST-NEW-1": (None, "New"),
        "AST-NEW-2": (None, "New"),
    }
    with pytest.raises(IntegrityError):
        with migration_db.begin() as conn:
            conn.execute(text("INSERT INTO assets (asset_code, serial_number) VALUES ('AST-DUP', 'SN-OLD')"))

    refused = _alembic("downgrade", SESSIONS)
    assert refused.returncode != 0
    assert "AST-NEW-1" in refused.stderr
    assert _version(migration_db) == OPTIONAL_SERIAL

    with migration_db.begin() as conn:
        conn.execute(text("UPDATE assets SET serial_number = asset_code WHERE serial_number IS NULL"))
    down = _alembic("downgrade", SESSIONS)
    assert down.returncode == 0, down.stderr
    assert _version(migration_db) == SESSIONS
    columns = {column["name"]: column for column in inspect(migration_db).get_columns("assets")}
    assert columns["serial_number"]["nullable"] is False
    assert "Refurbished" in columns["condition"]["default"]


@pytest.mark.integration
def test_optional_serial_upgrade_stops_when_assets_is_missing(migration_db):
    assert _alembic("upgrade", SESSIONS).returncode == 0
    failed = _alembic("upgrade", OPTIONAL_SERIAL)
    assert failed.returncode != 0
    assert "assets" in failed.stderr
    assert _version(migration_db) == SESSIONS
