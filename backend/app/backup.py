"""Database backups with pg_dump. Everything, including uploaded bills, is in PostgreSQL.

From the backend folder:

    .venv/Scripts/python -m app.backup                          # back up now, keep the newest BACKUP_KEEP
    .venv/Scripts/python -m app.backup --verify FILE            # check a backup can be read
    .venv/Scripts/python -m app.backup --restore-into NAME FILE # restore into a NEW, separate database

Schedule the first command daily (Windows Task Scheduler or cron) and copy the backup
folder to another machine or drive: a backup on the same disk does not survive a disk failure.
A restore never targets the live database; restore into a new database, check it,
then point DB_NAME at it.
"""

from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from app.core.config import get_settings

BACKUP_SUFFIX = ".dump"


def find_pg_tool(name: str, bin_dir: str = "") -> str:
    """Locate pg_dump / pg_restore: PG_BIN_DIR, then PATH, then common install folders."""
    exe = f"{name}.exe" if os.name == "nt" else name
    candidates: list[str] = []
    if bin_dir:
        candidates.append(str(Path(bin_dir) / exe))
    on_path = shutil.which(name)
    if on_path:
        candidates.append(on_path)
    patterns = (
        [r"C:\Program Files\PostgreSQL\*\bin"]
        if os.name == "nt"
        else ["/usr/lib/postgresql/*/bin", "/usr/pgsql-*/bin", "/usr/local/bin", "/usr/bin"]
    )
    for pattern in patterns:
        # Newest version first.
        for folder in sorted(glob.glob(pattern), reverse=True):
            candidates.append(str(Path(folder) / exe))
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    raise FileNotFoundError(f"{name} was not found. Install the PostgreSQL client tools or set PG_BIN_DIR in backend/.env.")


def _pg_env() -> dict[str, str]:
    """Connection settings for the PostgreSQL tools. The password goes in the environment, never the command line."""
    s = get_settings()
    env = dict(os.environ)
    env.update(
        {
            "PGHOST": s.db_host,
            "PGPORT": str(s.db_port),
            "PGUSER": s.db_user,
            "PGPASSWORD": s.db_password,
        }
    )
    return env


def create_backup(database: str | None = None, backup_dir: str | None = None, keep: int | None = None) -> Path:
    """Write <database>-<timestamp>.dump (compressed custom format) and remove the oldest beyond keep."""
    s = get_settings()
    database = database or s.db_name
    folder = Path(backup_dir or s.backup_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{database}-{datetime.now().strftime('%Y%m%d-%H%M%S')}{BACKUP_SUFFIX}"
    result = subprocess.run(
        [find_pg_tool("pg_dump", s.pg_bin_dir), "--format=custom", "--no-owner", f"--file={target}", database],
        env=_pg_env(),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        target.unlink(missing_ok=True)
        raise RuntimeError(f"pg_dump failed: {result.stderr.strip()}")
    prune_backups(folder, database, keep if keep is not None else s.backup_keep)
    return target


def prune_backups(folder: Path, database: str, keep: int) -> list[Path]:
    """Delete the oldest backups of this database so at most `keep` remain. Returns what was removed."""
    if keep < 1:
        return []
    backups = sorted(folder.glob(f"{database}-*{BACKUP_SUFFIX}"), key=lambda p: p.name)
    removed = backups[:-keep] if len(backups) > keep else []
    for old in removed:
        old.unlink()
    return removed


def verify_backup(path: Path) -> int:
    """Read the backup's table of contents; returns how many entries it holds."""
    s = get_settings()
    result = subprocess.run(
        [find_pg_tool("pg_restore", s.pg_bin_dir), "--list", str(path)],
        env=_pg_env(),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Backup cannot be read: {result.stderr.strip()}")
    return sum(1 for line in result.stdout.splitlines() if line and not line.startswith(";"))


def restore_into(path: Path, database: str) -> None:
    """Restore into a separate, empty database. Never the live database."""
    s = get_settings()
    if database == s.db_name:
        raise ValueError("Refusing to restore over the live database. Restore into a new database name.")
    env = _pg_env()
    created = subprocess.run(
        [find_pg_tool("createdb", s.pg_bin_dir), database], env=env, capture_output=True, text=True
    )
    if created.returncode != 0:
        raise RuntimeError(f"createdb failed: {created.stderr.strip()}")
    result = subprocess.run(
        [find_pg_tool("pg_restore", s.pg_bin_dir), "--no-owner", f"--dbname={database}", str(path)],
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"pg_restore failed: {result.stderr.strip()}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify", type=Path, metavar="FILE", help="check that a backup file can be read")
    parser.add_argument("--restore-into", metavar="NEW_DB", help="restore FILE into a new database with this name")
    parser.add_argument("file", nargs="?", type=Path, help="backup file for --restore-into")
    args = parser.parse_args(argv)

    try:
        if args.verify:
            print(f"OK: {args.verify} is readable ({verify_backup(args.verify)} entries).")
        elif args.restore_into:
            if not args.file:
                parser.error("--restore-into needs the backup FILE")
            restore_into(args.file, args.restore_into)
            print(f"Restored {args.file} into database {args.restore_into}.")
        else:
            path = create_backup()
            print(f"Backup written: {path} ({path.stat().st_size:,} bytes)")
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Backup error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
