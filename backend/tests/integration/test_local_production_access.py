"""The application engine stays writable. Production is not contacted."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import engine
from app.core.database_safety import allows_automatic_maintenance, enforce_test_database


def test_this_process_uses_a_local_database_without_read_only_mode(db: Session):
    settings = get_settings()
    enforce_test_database(settings.db_host, settings.db_name)
    assert allows_automatic_maintenance(settings.db_host, settings.db_name, settings.app_env) is True
    with engine.connect() as conn:
        assert conn.execute(text("SHOW default_transaction_read_only")).scalar() == "off"
    with db.begin():
        db.execute(text("UPDATE users SET full_name = full_name WHERE id = -1"))
