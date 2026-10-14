"""Backups of the test database: write, verify, rotate, restore into a separate database."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app import backup
from app.core.config import get_settings
from app.models.vendor import Vendor
from tests.conftest import TEST_DB_NAME, TEST_DATABASE_URL

RESTORE_DB = "asset_tracking_restore_check"

try:
    backup.find_pg_tool("pg_dump", get_settings().pg_bin_dir)
    HAVE_PG_TOOLS = True
except FileNotFoundError:
    HAVE_PG_TOOLS = False

needs_pg_tools = pytest.mark.skipif(not HAVE_PG_TOOLS, reason="PostgreSQL client tools are not installed")


def _drop_restore_db() -> None:
    subprocess.run(
        [backup.find_pg_tool("dropdb", get_settings().pg_bin_dir), "--if-exists", RESTORE_DB],
        env=backup._pg_env(),
        capture_output=True,
    )


@pytest.mark.integration
@needs_pg_tools
def test_backup_verify_and_restore_round_trip(db: Session, tmp_path: Path):
    db.add(Vendor(vendor_code="VEN-900", name="Backup Check Vendor", status="Active"))
    db.commit()

    path = backup.create_backup(database=TEST_DB_NAME, backup_dir=str(tmp_path), keep=5)
    assert path.is_file() and path.stat().st_size > 0
    assert backup.verify_backup(path) > 0

    _drop_restore_db()
    try:
        backup.restore_into(path, RESTORE_DB)
        restored = create_engine(TEST_DATABASE_URL.rsplit("/", 1)[0] + f"/{RESTORE_DB}")
        with restored.connect() as conn:
            names = conn.execute(text("SELECT name FROM vendors")).scalars().all()
        restored.dispose()
        assert "Backup Check Vendor" in names
    finally:
        _drop_restore_db()


@pytest.mark.unit
def test_old_backups_are_pruned_to_the_newest(tmp_path: Path):
    for stamp in ("20260101-000000", "20260102-000000", "20260103-000000", "20260104-000000"):
        (tmp_path / f"asset_tracking-{stamp}.dump").write_bytes(b"x")
    (tmp_path / "other_db-20250101-000000.dump").write_bytes(b"x")

    removed = backup.prune_backups(tmp_path, "asset_tracking", keep=2)

    assert sorted(p.name for p in removed) == [
        "asset_tracking-20260101-000000.dump",
        "asset_tracking-20260102-000000.dump",
    ]
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "asset_tracking-20260103-000000.dump",
        "asset_tracking-20260104-000000.dump",
        "other_db-20250101-000000.dump",
    ]


@pytest.mark.unit
def test_restore_refuses_the_live_database(tmp_path: Path):
    with pytest.raises(ValueError, match="live database"):
        backup.restore_into(tmp_path / "any.dump", get_settings().db_name)


@pytest.mark.unit
def test_unreadable_backup_is_reported(tmp_path: Path):
    if not HAVE_PG_TOOLS:
        pytest.skip("PostgreSQL client tools are not installed")
    broken = tmp_path / "broken.dump"
    broken.write_bytes(b"not a backup")
    with pytest.raises(RuntimeError, match="cannot be read"):
        backup.verify_backup(broken)
