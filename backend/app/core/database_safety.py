"""Runtime and test database checks.

A development process may use the database named in its environment, including
the company database. The Git branch is not an input. Tests stay on a local
disposable database. Schema patches, seed data, and scheduled maintenance run
for a local database and for the production server (APP_ENV=production). They
do not run when a development process is pointed at the company database.
"""

from __future__ import annotations

PRODUCTION_HOST = "192.168.1.160"
PRODUCTION_HOSTS = frozenset({PRODUCTION_HOST})
PRODUCTION_DB_NAME = "asset_tracking"
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _is_production_server(app_env: str) -> bool:
    return (app_env or "").strip().lower() == "production"


def targets_company_database(host: str, name: str) -> bool:
    """The company server, or the company database name on any non-local host."""
    normalized = (host or "").strip().lower()
    if normalized in PRODUCTION_HOSTS:
        return True
    return name == PRODUCTION_DB_NAME and normalized not in LOCAL_HOSTS


def enforce_runtime_database(host: str, name: str, app_env: str, secret_key: str = "") -> None:
    """Production server startup still requires a long secret.

    Development is allowed to open the database configured for this process.
    """
    if _is_production_server(app_env) and len(secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be at least 32 characters when APP_ENV is production.")


def allows_automatic_maintenance(host: str, name: str, app_env: str) -> bool:
    """Schema patches, seed, and scheduled writes belong on local startup and the VM."""
    if _is_production_server(app_env):
        return True
    return not targets_company_database(host, name)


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
