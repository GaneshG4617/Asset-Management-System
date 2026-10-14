"""Stop development and tests from opening the production database.

Production itself sets APP_ENV=production on the application VM. Every other
process must use a local database whose name is not asset_tracking.
"""

from __future__ import annotations

PRODUCTION_HOSTS = frozenset({"192.168.1.160"})
PRODUCTION_DB_NAME = "asset_tracking"
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def enforce_runtime_database(host: str, name: str, app_env: str, secret_key: str = "") -> None:
    """Raise before any connection when a non-production process targets production."""
    if (app_env or "").strip().lower() == "production":
        if len(secret_key) < 32:
            raise RuntimeError("SECRET_KEY must be at least 32 characters when APP_ENV is production.")
        return
    normalized = (host or "").strip().lower()
    if normalized in PRODUCTION_HOSTS or name == PRODUCTION_DB_NAME:
        raise RuntimeError(
            "Refusing to open the production database from a non-production process. "
            "Point DB_HOST at 127.0.0.1 and DB_NAME at a disposable database, "
            "or set APP_ENV=production only on the application server."
        )


def enforce_test_database(host: str, name: str) -> None:
    """Tests never follow a remote host, including when APP_ENV is production."""
    normalized = (host or "").strip().lower()
    if normalized not in LOCAL_HOSTS:
        raise RuntimeError(
            f"Refusing to run tests against database host {host!r}. "
            "Tests only use PostgreSQL on localhost. "
            "Set DB_HOST=127.0.0.1 and a disposable DB_NAME before pytest."
        )
    if name == PRODUCTION_DB_NAME:
        raise RuntimeError(
            "Refusing to run tests while DB_NAME is asset_tracking. "
            "Point DB_NAME at a disposable local database first."
        )
