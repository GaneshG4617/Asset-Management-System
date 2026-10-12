"""Token handling, session revocation, attempt limits and first-admin seeding."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import resolve_secret_key
from app.core.security import create_reset_token
from app.models.password_reset import PasswordResetOtp
from app.models.user import User
from app.seed import _ensure_first_admin
from app.services.rate_limit import AttemptLimiter, client_key


def _login(client: TestClient, email: str, password: str):
    return client.post("/api/auth/login", data={"username": email, "password": password})


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.integration
def test_reset_token_is_not_a_login_token(client: TestClient, admin_user: User, db: Session):
    record = PasswordResetOtp(email=admin_user.email, otp_hash="x", expires_at=admin_user.created_at, attempts=0)
    db.add(record)
    db.commit()
    token = create_reset_token(admin_user.email, record.id)

    response = client.get("/api/auth/me", headers=_bearer(token))
    assert response.status_code == 401


@pytest.mark.integration
def test_change_password_signs_out_other_sessions(client: TestClient, admin_user: User):
    first = _login(client, admin_user.email, "AdminPass123!").json()["access_token"]
    second = _login(client, admin_user.email, "AdminPass123!").json()["access_token"]

    changed = client.post(
        "/api/auth/change-password",
        headers=_bearer(first),
        json={"current_password": "AdminPass123!", "new_password": "NewPass456!"},
    )
    assert changed.status_code == 200, changed.text
    fresh = changed.json()["access_token"]

    assert client.get("/api/auth/me", headers=_bearer(first)).status_code == 401
    assert client.get("/api/auth/me", headers=_bearer(second)).status_code == 401
    assert client.get("/api/auth/me", headers=_bearer(fresh)).status_code == 200


@pytest.mark.integration
def test_password_reset_signs_out_existing_sessions(client: TestClient, admin_user: User):
    old = _login(client, admin_user.email, "AdminPass123!").json()["access_token"]
    captured: dict[str, str] = {}

    with patch(
        "app.services.password_reset.send_password_reset_otp",
        side_effect=lambda to, otp: captured.update(otp=otp),
    ):
        assert client.post("/api/auth/forgot-password/send-otp", json={"email": admin_user.email}).status_code == 200
    verified = client.post(
        "/api/auth/forgot-password/verify-otp",
        json={"email": admin_user.email, "otp": captured["otp"]},
    )
    reset = client.post(
        "/api/auth/forgot-password/reset",
        json={"reset_token": verified.json()["reset_token"], "new_password": "FreshPass789!"},
    )
    assert reset.status_code == 200, reset.text

    assert client.get("/api/auth/me", headers=_bearer(old)).status_code == 401


@pytest.mark.integration
def test_repeated_wrong_passwords_lock_the_account_for_a_while(
    client: TestClient, admin_user: User, normal_user: User
):
    for _ in range(5):
        assert _login(client, admin_user.email, "wrong-password").status_code == 401

    locked = _login(client, admin_user.email, "AdminPass123!")
    assert locked.status_code == 429
    assert "Too many failed sign-in attempts" in locked.json()["detail"]
    assert int(locked.headers["Retry-After"]) > 0

    # Another account from the same client is not affected by this account's lock.
    assert _login(client, normal_user.email, "UserPass123!").status_code == 200


@pytest.mark.integration
def test_successful_sign_in_clears_earlier_failures(client: TestClient, admin_user: User):
    for _ in range(4):
        _login(client, admin_user.email, "wrong-password")
    assert _login(client, admin_user.email, "AdminPass123!").status_code == 200
    for _ in range(4):
        assert _login(client, admin_user.email, "wrong-password").status_code == 401
    assert _login(client, admin_user.email, "AdminPass123!").status_code == 200


@pytest.mark.integration
def test_forgot_password_requests_are_limited_per_client(client: TestClient, admin_user: User):
    for _ in range(20):
        response = client.post(
            "/api/auth/forgot-password/verify-otp",
            json={"email": admin_user.email, "otp": "000000"},
        )
        assert response.status_code == 400
    limited = client.post(
        "/api/auth/forgot-password/verify-otp",
        json={"email": admin_user.email, "otp": "000000"},
    )
    assert limited.status_code == 429


@pytest.mark.unit
def test_attempt_limiter_window_and_reset():
    limiter = AttemptLimiter(max_attempts=2, window_seconds=60)
    assert limiter.retry_after("a") == 0
    limiter.hit("a")
    limiter.hit("a")
    assert 0 < limiter.retry_after("a") <= 60
    assert limiter.retry_after("b") == 0
    limiter.reset("a")
    assert limiter.retry_after("a") == 0


@pytest.mark.unit
def test_client_key_trusts_forwarded_header_only_from_local_proxy():
    proxied = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"x-forwarded-for": "10.0.0.7, 127.0.0.1"})
    direct = SimpleNamespace(client=SimpleNamespace(host="10.0.0.9"), headers={"x-forwarded-for": "1.2.3.4"})
    assert client_key(proxied) == "10.0.0.7"
    assert client_key(direct) == "10.0.0.9"


@pytest.mark.unit
def test_placeholder_secret_is_replaced_by_a_saved_random_key(tmp_path: Path):
    secret_file = tmp_path / "data" / "secret_key"
    first = resolve_secret_key("change-me-to-a-long-random-string", secret_file)
    assert len(first) >= 32
    assert secret_file.read_text(encoding="utf-8") == first
    assert resolve_secret_key("", secret_file) == first
    assert resolve_secret_key("dev-secret-key", secret_file) == first

    custom = "x" * 40
    assert resolve_secret_key(custom, secret_file) == custom


@pytest.mark.unit
def test_first_admin_is_created_only_when_no_admin_exists(db: Session, capsys):
    _ensure_first_admin(db, "boot@test.com", "")
    db.commit()
    created = db.query(User).filter(User.email == "boot@test.com").one()
    assert created.role == "Admin"
    printed = capsys.readouterr().out
    assert "temporary password" in printed

    # The bootstrap account is removed after another Admin exists: it never comes back.
    created.role = "User"
    db.add(User(email="real-admin@test.com", full_name="Real", hashed_password="x", role="Admin", permissions={}))
    db.delete(created)
    db.commit()
    _ensure_first_admin(db, "boot@test.com", "")
    db.commit()
    assert db.query(User).filter(User.email == "boot@test.com").first() is None
