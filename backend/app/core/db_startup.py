"""Bounded production-startup retries for a database that is briefly unreachable.

The revision check itself is unchanged. This module only decides whether a
failed check was a transient network or server-start problem and, if so, waits
and tries again. It never runs Alembic, schema patches, or seed data.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable

from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app.core.database_revision import ProductionRevisionError, ensure_production_database_revision

# Phrases from libpq / PostgreSQL for failures that can clear without a config change.
_TRANSIENT_MARKERS = (
    "no route to host",
    "network is unreachable",
    "connection refused",
    "connection timed out",
    "timeout expired",
    "could not connect to server",
    "could not receive data from server",
    "server closed the connection",
    "connection reset",
    "the database system is starting up",
    "the database system is shutting down",
    "too many connections",
    "could not translate host name",
    "temporary failure in name resolution",
    "name or service not known",
)

# Failures that will not start working because this process waited.
_PERMANENT_MARKERS = (
    "password authentication failed",
    "authentication failed",
    "no pg_hba.conf entry",
    "pg_hba.conf rejects",
    "no password supplied",
    "fe_sendauth",
    "does not exist",
    "permission denied",
    "ssl connection is required",
    "certificate verify failed",
)


def is_transient_database_error(exc: BaseException) -> bool:
    """True only for connectivity failures that a later attempt may survive.

    Revision mismatches and authentication or configuration errors are not
    transient, including when they are wrapped in ProductionRevisionError.
    """
    if isinstance(exc, ProductionRevisionError):
        cause = exc.__cause__
        if cause is None:
            return False
        return is_transient_database_error(cause)
    text = _error_text(exc)
    if any(marker in text for marker in _PERMANENT_MARKERS):
        return False
    if any(marker in text for marker in _TRANSIENT_MARKERS):
        return True
    return isinstance(exc, OperationalError)


def public_failure_reason(exc: BaseException) -> str:
    """A short reason safe to print. Connection strings and passwords are omitted."""
    text = _error_text(exc)
    for marker in _PERMANENT_MARKERS + _TRANSIENT_MARKERS:
        if marker in text:
            return marker
    if isinstance(exc, OperationalError) or (
        isinstance(exc, ProductionRevisionError) and exc.__cause__ is not None
    ):
        return "database connection failed"
    return "startup check failed"


def wait_for_production_revision(
    engine: Engine,
    *,
    timeout: float,
    initial_delay: float,
    max_delay: float,
    host: str,
    port: int,
    sleep: Callable[[float], None] | None = None,
    monotonic: Callable[[], float] | None = None,
    random_unit: Callable[[], float] | None = None,
) -> str:
    """Return the release head once the database can be read and matches it.

    ``timeout`` is the whole wait, not the gap between attempts. Zero tries
    once and then raises. Permanent errors are raised on the first attempt.
    """
    pause = time.sleep if sleep is None else sleep
    clock = time.monotonic if monotonic is None else monotonic
    unit = random.random if random_unit is None else random_unit
    budget = max(0.0, float(timeout))
    delay = max(0.0, float(initial_delay))
    ceiling = max(delay, float(max_delay))
    deadline = clock() + budget
    attempt = 0
    while True:
        attempt += 1
        try:
            return ensure_production_database_revision(engine)
        except ProductionRevisionError as exc:
            if not is_transient_database_error(exc):
                raise
            remaining = deadline - clock()
            if budget <= 0 or remaining <= 0:
                if budget <= 0:
                    raise
                raise ProductionRevisionError(
                    f"PostgreSQL at {host}:{port} stayed unreachable for {budget:g}s "
                    f"after {attempt} attempts ({public_failure_reason(exc)}). "
                    "Startup aborted and the database was not modified. "
                    "Alembic migrations are not run automatically."
                ) from exc
            gap = min(_next_delay(delay, ceiling, unit), remaining)
            print(
                f"[startup] PostgreSQL at {host}:{port} is not reachable "
                f"(attempt {attempt}, {public_failure_reason(exc)}). "
                f"Retrying in {gap:.1f}s. The database was not modified."
            )
            pause(gap)
            delay = min(delay * 2, ceiling)
            _dispose_quietly(engine)


def _next_delay(delay: float, ceiling: float, unit: Callable[[], float]) -> float:
    base = min(max(0.0, delay), ceiling)
    try:
        spread = float(unit())
    except (TypeError, ValueError):
        spread = 0.0
    if spread < 0:
        spread = 0.0
    if spread > 1:
        spread = 1.0
    # Up to 25% extra, still capped by the caller's remaining timeout.
    return min(ceiling, base + (base * 0.25 * spread))


def _dispose_quietly(engine: Engine) -> None:
    dispose = getattr(engine, "dispose", None)
    if not callable(dispose):
        return
    try:
        dispose()
    except Exception:
        return


def _error_text(exc: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        parts.append(str(current))
        current = current.__cause__ or current.__context__
    return " ".join(parts).lower()
