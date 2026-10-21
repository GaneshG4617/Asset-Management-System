"""Server-side idle expiry. The eight-hour token lifetime is not extended by activity."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, decode_access_token
from app.models.user import User
from app.services.sessions import authorize_session
from tests.conftest import TestingSessionLocal

# The configured idle window. A session at exactly this age is already expired.
IDLE_MINUTES = get_settings().idle_timeout_minutes


def _login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _sid(token: str) -> uuid.UUID:
    payload = decode_access_token(token)
    assert payload is not None
    return uuid.UUID(payload["sid"])


def _set_age(db: Session, session_id: uuid.UUID, *, idle_minutes: float | None = None, absolute_seconds: float | None = None) -> None:
    assignments: list[str] = []
    params: dict[str, object] = {"id": session_id}
    if idle_minutes is not None:
        assignments.append("last_activity_at = statement_timestamp() - (:idle_minutes * INTERVAL '1 minute')")
        params["idle_minutes"] = idle_minutes
    if absolute_seconds is not None:
        assignments.append("absolute_expires_at = statement_timestamp() + (:absolute_seconds * INTERVAL '1 second')")
        params["absolute_seconds"] = absolute_seconds
    db.execute(text(f"UPDATE user_sessions SET {', '.join(assignments)} WHERE id = :id"), params)
    db.commit()


def _activity(db: Session, session_id: uuid.UUID) -> datetime | None:
    db.rollback()
    return db.execute(
        text("SELECT last_activity_at FROM user_sessions WHERE id = :id"),
        {"id": session_id},
    ).scalar()


def _absolute(db: Session, session_id: uuid.UUID) -> datetime:
    db.rollback()
    value = db.execute(
        text("SELECT absolute_expires_at FROM user_sessions WHERE id = :id"),
        {"id": session_id},
    ).scalar()
    assert value is not None
    return value


def test_an_active_session_is_accepted(client: TestClient, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == admin_user.email


def test_idle_timeout_is_at_least_two_hours():
    assert IDLE_MINUTES >= 120


def test_a_session_inside_the_idle_window_is_accepted_and_refreshed(client: TestClient, db: Session, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    session_id = _sid(token)
    before = _absolute(db, session_id)
    _set_age(db, session_id, idle_minutes=IDLE_MINUTES - 1)
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    activity = _activity(db, session_id)
    assert activity is not None
    assert datetime.now(timezone.utc) - activity < timedelta(minutes=1)
    assert _absolute(db, session_id) == before


def test_a_session_idle_for_the_full_window_is_rejected(client: TestClient, db: Session, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    session_id = _sid(token)
    _set_age(db, session_id, idle_minutes=IDLE_MINUTES)
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert "inactivity" in response.json()["detail"]
    assert _activity(db, session_id) is None


def test_background_reloads_do_not_refresh_the_idle_deadline(client: TestClient, db: Session, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    session_id = _sid(token)
    _set_age(db, session_id, idle_minutes=10)
    before = _activity(db, session_id)
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}", "X-Session-Activity": "background"},
    )
    assert response.status_code == 200
    assert _activity(db, session_id) == before


def test_activity_does_not_extend_the_absolute_lifetime(client: TestClient, db: Session, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    payload = decode_access_token(token)
    assert payload is not None
    issued_exp = datetime.fromtimestamp(payload["exp"], timezone.utc)
    assert issued_exp - datetime.now(timezone.utc) < timedelta(hours=8, minutes=1)
    session_id = _sid(token)
    _set_age(db, session_id, absolute_seconds=-1)
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert "ended" in response.json()["detail"]


def test_logout_and_password_change_still_invalidate_the_previous_token(client: TestClient, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401

    fresh = _login(client, admin_user.email, "AdminPass123!")
    changed = client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {fresh}"},
        json={"current_password": "AdminPass123!", "new_password": "NextPass456!"},
    )
    assert changed.status_code == 200, changed.text
    new_token = changed.json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {fresh}"}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200


def test_a_token_without_a_session_is_rejected(client: TestClient, admin_user: User):
    token = create_access_token(subject=admin_user.email, extra={"role": "Admin", "tv": 0})
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_a_session_touch_refreshes_the_idle_deadline_only(client: TestClient, db: Session, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    session_id = _sid(token)
    before_absolute = _absolute(db, session_id)
    _set_age(db, session_id, idle_minutes=10)
    before = _activity(db, session_id)
    response = client.post("/api/auth/session/touch", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 204
    activity = _activity(db, session_id)
    assert activity is not None and before is not None and activity > before
    assert _absolute(db, session_id) == before_absolute


def test_unauthenticated_requests_do_not_refresh_a_session(client: TestClient, db: Session, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    session_id = _sid(token)
    _set_age(db, session_id, idle_minutes=10)
    before = _activity(db, session_id)
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/auth/login", data={"username": "nobody@test.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/session/touch").status_code == 401
    assert _activity(db, session_id) == before


def test_one_user_cannot_refresh_another_users_session(
    client: TestClient, db: Session, admin_user: User, normal_user: User
):
    admin_token = _login(client, admin_user.email, "AdminPass123!")
    user_token = _login(client, normal_user.email, "UserPass123!")
    session_id = _sid(admin_token)
    _set_age(db, session_id, idle_minutes=10)
    before = _activity(db, session_id)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {user_token}"}).status_code == 200
    assert _activity(db, session_id) == before


def test_concurrent_requests_cannot_revive_an_expired_session(db: Session, client: TestClient, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!")
    session_id = _sid(token)
    user_id = admin_user.id
    token_version = int(admin_user.token_version or 0)
    _set_age(db, session_id, idle_minutes=IDLE_MINUTES + 1)
    barrier = threading.Barrier(2)
    results: list[str] = []
    errors: list[BaseException] = []

    def hit() -> None:
        try:
            barrier.wait(timeout=5)
            other = TestingSessionLocal()
            try:
                results.append(authorize_session(other, session_id, user_id, token_version, slide=True))
            finally:
                other.close()
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=hit), threading.Thread(target=hit)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len(results) == 2
    # The second request can find the row already removed. Neither is allowed to accept it.
    assert set(results) <= {"idle", "missing"}
    assert _activity(db, session_id) is None
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
