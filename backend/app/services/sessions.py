"""Open, check, and drop login sessions.

The check runs in its own transaction so a later rollback of the request cannot
undo the activity timestamp, and so two requests cannot both revive a session
that has already been idle for too long. The update matches only a row that is
still inside the idle window and still inside the absolute expiry. An expired
row is never written with a new timestamp.
"""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token

SessionCheck = Literal["ok", "idle", "absolute", "missing"]


def issue_user_token(user: object) -> str:
    """Start a session and return its access token. The user row must already be committed."""
    settings = get_settings()
    session_id = uuid.uuid4()
    token_version = int(getattr(user, "token_version", 0) or 0)
    bind = _bind_for(user)
    with bind.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO user_sessions (
                    id, user_id, token_version, last_activity_at, absolute_expires_at
                )
                VALUES (
                    :id,
                    :user_id,
                    :token_version,
                    statement_timestamp(),
                    statement_timestamp() + (:lifetime_minutes * INTERVAL '1 minute')
                )
                """
            ),
            {
                "id": session_id,
                "user_id": getattr(user, "id"),
                "token_version": token_version,
                "lifetime_minutes": settings.access_token_expire_minutes,
            },
        )
    return create_access_token(
        subject=getattr(user, "email"),
        extra={"role": getattr(user, "role"), "tv": token_version, "sid": str(session_id)},
    )


def revoke_user_sessions(db: Session, user_id: int) -> None:
    """Drop every session for this account. Call in the same transaction as the token_version bump."""
    db.execute(text("DELETE FROM user_sessions WHERE user_id = :user_id"), {"user_id": user_id})


def authorize_session(
    db: Session,
    session_id: uuid.UUID,
    user_id: int,
    token_version: int,
    *,
    slide: bool,
) -> SessionCheck:
    """Accept the session, or say why not. Sliding updates last_activity only when the row is still valid."""
    settings = get_settings()
    bind = db.get_bind()
    with bind.begin() as conn:
        updated = conn.execute(
            text(
                """
                UPDATE user_sessions
                SET last_activity_at = CASE
                    WHEN :slide THEN statement_timestamp()
                    ELSE last_activity_at
                END
                WHERE id = :id
                  AND user_id = :user_id
                  AND token_version = :token_version
                  AND last_activity_at > statement_timestamp() - (:idle_minutes * INTERVAL '1 minute')
                  AND absolute_expires_at > statement_timestamp()
                RETURNING id
                """
            ),
            {
                "slide": slide,
                "id": session_id,
                "user_id": user_id,
                "token_version": token_version,
                "idle_minutes": settings.idle_timeout_minutes,
            },
        ).first()
        if updated is not None:
            _delete_expired(conn, settings.idle_timeout_minutes)
            return "ok"
        reason = conn.execute(
            text(
                """
                SELECT
                    last_activity_at <= statement_timestamp() - (:idle_minutes * INTERVAL '1 minute') AS is_idle,
                    absolute_expires_at <= statement_timestamp() AS is_absolute
                FROM user_sessions
                WHERE id = :id AND user_id = :user_id AND token_version = :token_version
                """
            ),
            {
                "id": session_id,
                "user_id": user_id,
                "token_version": token_version,
                "idle_minutes": settings.idle_timeout_minutes,
            },
        ).first()
        _delete_expired(conn, settings.idle_timeout_minutes)
    if reason is None:
        return "missing"
    if reason.is_idle:
        return "idle"
    if reason.is_absolute:
        return "absolute"
    return "missing"


def _delete_expired(conn, idle_minutes: int) -> None:
    conn.execute(
        text(
            """
            DELETE FROM user_sessions
            WHERE absolute_expires_at <= statement_timestamp()
               OR last_activity_at <= statement_timestamp() - (:idle_minutes * INTERVAL '1 minute')
            """
        ),
        {"idle_minutes": idle_minutes},
    )


def _bind_for(user: object):
    """Use the session that loaded the user, so tests and the app write to the same database."""
    inspection = getattr(user, "_sa_instance_state", None)
    session = getattr(inspection, "session", None) if inspection is not None else None
    if session is not None:
        return session.get_bind()
    from app.core.database import engine

    return engine
