"""Fail closed when production is not already at this release's Alembic head.

The check runs before schema patches, seed data, and health synchronization.
It only reads ``alembic_version`` inside ``BEGIN READ ONLY`` and then rolls
that transaction back. It never calls Alembic upgrade, stamp, or downgrade.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

_BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SCRIPT_LOCATION = _BACKEND_DIR / "alembic"

# Sent as written. Anything else is refused before it reaches the driver.
_BEGIN_READ_ONLY = "BEGIN READ ONLY"
_VERSION_TABLE = (
    "SELECT 1 FROM information_schema.tables "
    "WHERE table_schema = 'public' AND table_name = 'alembic_version'"
)
_VERSIONS = "SELECT version_num FROM alembic_version ORDER BY version_num"
_ALLOWED_SQL = frozenset({_BEGIN_READ_ONLY, _VERSION_TABLE, _VERSIONS})

_UNCHANGED = (
    "Startup aborted and the database was not modified. "
    "Alembic migrations are not run automatically."
)
_MANUAL_UPGRADE = "Run `alembic upgrade head` from the backend directory before starting. "


class ProductionRevisionError(RuntimeError):
    """Production startup must stop. The database was not modified."""


class ReleaseRevision(NamedTuple):
    head: str
    known: frozenset[str]
    ancestors: frozenset[str]


def load_release_revision(script_location: Path | None = None) -> ReleaseRevision:
    """The single Alembic head shipped with this release, from the migration files."""
    location = Path(script_location) if script_location is not None else DEFAULT_SCRIPT_LOCATION
    try:
        script = ScriptDirectory(str(location))
        heads = tuple(sorted(script.get_heads()))
        known = frozenset(revision.revision for revision in script.walk_revisions())
    except CommandError as exc:
        raise ProductionRevisionError(
            f"Cannot determine this release's Alembic head ({exc}). {_UNCHANGED}"
        ) from exc
    if len(heads) != 1:
        rendered = ", ".join(heads) if heads else "none"
        kind = "multiple" if len(heads) > 1 else "unrecognized"
        raise ProductionRevisionError(
            f"This release has {kind} Alembic heads ({rendered}). {_UNCHANGED}"
        )
    head = heads[0]
    return ReleaseRevision(head=head, known=known, ancestors=_ancestors(script, head))


def release_head(script_location: Path | None = None) -> str:
    return load_release_revision(script_location).head


def read_database_revisions(connection: Connection) -> tuple[str, ...]:
    """Read ``public.alembic_version`` inside a read-only transaction.

    The caller rolls the transaction back. A missing table is an unmigrated
    database, represented as an empty tuple, not a connection failure.
    """
    _execute_allowed(connection, _BEGIN_READ_ONLY)
    if _execute_allowed(connection, _VERSION_TABLE).first() is None:
        return ()
    values = _execute_allowed(connection, _VERSIONS).scalars().all()
    return tuple(str(value).strip() for value in values if value is not None)


def ensure_production_database_revision(
    engine: Engine,
    *,
    script_location: Path | None = None,
) -> str:
    """Return the release head when the database is exactly there.

    Raises ProductionRevisionError when the revision is missing, behind,
    ahead or unrecognized, when several revisions are stamped, or when the
    revision cannot be read. No schema or data change is committed.
    """
    release = load_release_revision(script_location)
    try:
        with engine.connect() as connection:
            try:
                current = read_database_revisions(connection)
            except Exception:
                _rollback_best_effort(connection)
                raise
            _end_read_transaction(connection)
    except ProductionRevisionError:
        raise
    except SQLAlchemyError as exc:
        raise ProductionRevisionError(
            f"Cannot read the production database revision because the database connection failed. {_UNCHANGED}"
        ) from exc
    _require_exact_head(current, release)
    return release.head


def _execute_allowed(connection: Connection, sql: str):
    if sql not in _ALLOWED_SQL:
        raise ProductionRevisionError(
            "Revision check refused to run an unexpected SQL statement. " + _UNCHANGED
        )
    return connection.exec_driver_sql(sql)


def _ancestors(script: ScriptDirectory, head: str) -> frozenset[str]:
    found: set[str] = set()
    pending = [head]
    while pending:
        current = script.get_revision(pending.pop())
        for parent in _parents(current.down_revision):
            if parent not in found:
                found.add(parent)
                pending.append(parent)
    return frozenset(found)


def _parents(down_revision: str | tuple[str, ...] | None) -> tuple[str, ...]:
    if down_revision is None:
        return ()
    if isinstance(down_revision, str):
        return (down_revision,)
    return tuple(down_revision)


def _require_exact_head(current: tuple[str, ...], release: ReleaseRevision) -> None:
    if len(current) > 1:
        rendered = ", ".join(current)
        raise ProductionRevisionError(
            "Production database has multiple Alembic revisions "
            f"({rendered}). This release expects only {release.head}. {_UNCHANGED}"
        )
    if not current:
        raise ProductionRevisionError(
            "Production database has no Alembic revision. "
            f"This release requires {release.head}. "
            "Startup aborted before schema patches, seed data, and health synchronization. "
            f"{_MANUAL_UPGRADE}{_UNCHANGED}"
        )
    revision = current[0]
    if revision == release.head:
        return
    if revision not in release.known:
        raise ProductionRevisionError(
            f"Production database revision {revision} is unrecognized in this release "
            f"(expected {release.head}). The database may be ahead of this release. {_UNCHANGED}"
        )
    if revision in release.ancestors:
        raise ProductionRevisionError(
            f"Production database revision {revision} is behind this release "
            f"(expected {release.head}). "
            "Startup aborted before schema patches, seed data, and health synchronization. "
            f"{_MANUAL_UPGRADE}{_UNCHANGED}"
        )
    raise ProductionRevisionError(
        f"Production database revision {revision} is not the head of this release "
        f"({release.head}). {_UNCHANGED}"
    )


def _end_read_transaction(connection: Connection) -> None:
    try:
        connection.rollback()
    except SQLAlchemyError:
        _invalidate(connection)
        raise


def _rollback_best_effort(connection: Connection) -> None:
    try:
        _end_read_transaction(connection)
    except SQLAlchemyError:
        return


def _invalidate(connection: Connection) -> None:
    invalidate = getattr(connection, "invalidate", None)
    if not callable(invalidate):
        return
    try:
        invalidate()
    except Exception:
        return
