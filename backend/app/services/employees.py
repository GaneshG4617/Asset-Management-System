from sqlalchemy import text
from sqlalchemy.orm import Session

HISTORY_UPDATE_TRIGGER = "trg_asset_history_no_update"


def _history_update_trigger_exists(db: Session) -> bool:
    return bool(
        db.execute(
            text(
                """
                SELECT 1
                FROM pg_trigger t
                JOIN pg_class c ON c.oid = t.tgrelid
                WHERE t.tgname = :name
                  AND c.relname = 'asset_history'
                  AND NOT t.tgisinternal
                """
            ),
            {"name": HISTORY_UPDATE_TRIGGER},
        ).scalar()
    )


def detach_employee_from_history(db: Session, employee_id: int) -> None:
    """Clear employee FKs on history without violating the append-only trigger."""
    has_trigger = _history_update_trigger_exists(db)
    if has_trigger:
        db.execute(text(f"ALTER TABLE asset_history DISABLE TRIGGER {HISTORY_UPDATE_TRIGGER}"))
    try:
        db.execute(
            text("UPDATE asset_history SET from_employee_id = NULL WHERE from_employee_id = :id"),
            {"id": employee_id},
        )
        db.execute(
            text("UPDATE asset_history SET to_employee_id = NULL WHERE to_employee_id = :id"),
            {"id": employee_id},
        )
    finally:
        if has_trigger:
            db.execute(text(f"ALTER TABLE asset_history ENABLE TRIGGER {HISTORY_UPDATE_TRIGGER}"))
