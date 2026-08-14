from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.models.asset import AssetHistory


def append_history(
    db: Session,
    *,
    asset_id: int,
    action: str,
    description: str,
    performed_by: str | None = None,
    from_employee_id: int | None = None,
    to_employee_id: int | None = None,
    event_date: date | None = None,
    metadata: dict[str, Any] | None = None,
) -> AssetHistory:
    entry = AssetHistory(
        asset_id=asset_id,
        action=action,
        description=description,
        performed_by=performed_by,
        from_employee_id=from_employee_id,
        to_employee_id=to_employee_id,
        event_date=event_date,
        metadata_json=metadata,
    )
    db.add(entry)
    return entry
