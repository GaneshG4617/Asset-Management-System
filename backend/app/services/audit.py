"""Account activity log: who signed in or out, and who changed accounts or passwords."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.actor import current_actor_email
from app.models.audit import AuditEvent

LOGIN_SUCCEEDED = "LOGIN_SUCCEEDED"
LOGIN_FAILED = "LOGIN_FAILED"
LOGIN_BLOCKED = "LOGIN_BLOCKED"
LOGOUT = "LOGOUT"
PASSWORD_CHANGED = "PASSWORD_CHANGED"
PASSWORD_RESET = "PASSWORD_RESET"
USER_CREATED = "USER_CREATED"
USER_UPDATED = "USER_UPDATED"
USER_DELETED = "USER_DELETED"
EMPLOYEE_STATUS_CHANGED = "EMPLOYEE_STATUS_CHANGED"


def record_event(
    db: Session,
    action: str,
    *,
    target: str | None = None,
    actor_email: str | None = None,
    details: dict[str, Any] | None = None,
    client: str | None = None,
    commit: bool = False,
) -> AuditEvent:
    """Add an activity entry. The actor defaults to the signed-in account of this request.

    commit=True writes it on its own, for events where nothing else is saved (a failed
    sign-in); otherwise it is saved with the change it describes.
    """
    actor = actor_email if actor_email is not None else current_actor_email()
    event = AuditEvent(
        action=action,
        # "" means nobody was signed in (for example a failed sign-in).
        actor_email=actor or None,
        target=target,
        details=details,
        client=(client or None) and client[:64],
    )
    db.add(event)
    if commit:
        db.commit()
    return event
