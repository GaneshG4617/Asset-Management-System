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
    # The local proxy appends the real caller address as the last entry.
    proxied = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"x-forwarded-for": "10.0.0.7"})
    direct = SimpleNamespace(client=SimpleNamespace(host="10.0.0.9"), headers={"x-forwarded-for": "1.2.3.4"})
    assert client_key(proxied) == "10.0.0.7"
    assert client_key(direct) == "10.0.0.9"


@pytest.mark.unit
def test_client_key_ignores_addresses_made_up_by_the_caller():
    # The caller sent "X-Forwarded-For: 6.6.6.6"; the proxy appended the real address.
    spoofed = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"), headers={"x-forwarded-for": "6.6.6.6, 1.1.1.1,10.0.0.7"}
    )
    assert client_key(spoofed) == "10.0.0.7"


@pytest.mark.integration
def test_made_up_forwarded_addresses_do_not_reset_the_client_limit(client: TestClient, admin_user: User):
    """TestClient connects as "testclient", so headers it sends are never trusted at all."""
    for n in range(20):
        response = client.post(
            "/api/auth/forgot-password/verify-otp",
            headers={"x-forwarded-for": f"9.9.9.{n}"},
            json={"email": admin_user.email, "otp": "000000"},
        )
        assert response.status_code == 400
    limited = client.post(
        "/api/auth/forgot-password/verify-otp",
        headers={"x-forwarded-for": "9.9.9.250"},
        json={"email": admin_user.email, "otp": "000000"},
    )
    assert limited.status_code == 429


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


@pytest.mark.integration
def test_logout_ends_the_session_on_the_server(client: TestClient, admin_user: User):
    token = _login(client, admin_user.email, "AdminPass123!").json()["access_token"]
    assert client.get("/api/auth/me", headers=_bearer(token)).status_code == 200

    assert client.post("/api/auth/logout", headers=_bearer(token)).status_code == 204
    # The same token, copied before logout, no longer works.
    assert client.get("/api/auth/me", headers=_bearer(token)).status_code == 401
    # Signing in again works normally.
    fresh = _login(client, admin_user.email, "AdminPass123!").json()["access_token"]
    assert client.get("/api/auth/me", headers=_bearer(fresh)).status_code == 200


@pytest.mark.integration
def test_logout_needs_a_valid_session(client: TestClient):
    assert client.post("/api/auth/logout").status_code == 401


@pytest.mark.integration
def test_lockout_from_one_computer_does_not_lock_out_the_owner_elsewhere(
    client: TestClient, admin_user: User, monkeypatch
):
    where = {"ip": "10.0.0.66"}
    monkeypatch.setattr("app.routers.auth.client_key", lambda request: where["ip"])

    for _ in range(5):
        assert _login(client, admin_user.email, "wrong-password").status_code == 401
    assert _login(client, admin_user.email, "AdminPass123!").status_code == 429

    where["ip"] = "10.0.0.5"  # the real owner, at their own desk
    assert _login(client, admin_user.email, "AdminPass123!").status_code == 200


@pytest.mark.integration
def test_guessing_from_many_computers_does_not_lock_the_account(
    client: TestClient, admin_user: User, monkeypatch
):
    """Failures are counted per computer. They do not lock the account everywhere."""
    where = {"ip": ""}
    monkeypatch.setattr("app.routers.auth.client_key", lambda request: where["ip"])
    for n in range(30):
        where["ip"] = f"10.1.0.{n}"
        assert _login(client, admin_user.email, "wrong-password").status_code == 401
    where["ip"] = "10.1.0.200"
    assert _login(client, admin_user.email, "AdminPass123!").status_code == 200


@pytest.mark.integration
def test_unknown_email_still_checks_a_password(client: TestClient, admin_user: User, monkeypatch):
    """A wrong email does the same password work as a wrong password, so timing reveals nothing."""
    checked: list[str] = []
    from app.routers import auth as auth_router

    real = auth_router.verify_password
    monkeypatch.setattr(auth_router, "verify_password", lambda pw, hashed: checked.append(hashed) or real(pw, hashed))

    assert _login(client, "nobody@test.com", "whatever").status_code == 401
    assert _login(client, admin_user.email, "wrong-password").status_code == 401
    assert len(checked) == 2
    assert checked[0] == auth_router._TIMING_HASH


@pytest.mark.integration
def test_weak_new_passwords_are_refused_everywhere(client: TestClient, admin_user: User, auth_headers: dict):
    created = client.post(
        "/api/users",
        headers=auth_headers,
        json={"email": "new@test.com", "full_name": "New", "password": "password1", "role": "User"},
    )
    assert created.status_code == 400
    assert "too common" in created.json()["detail"]

    changed = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": "AdminPass123!", "new_password": "short1"},
    )
    assert changed.status_code == 400
    assert "at least 8 characters" in changed.json()["detail"]

    captured: dict[str, str] = {}
    with patch(
        "app.services.password_reset.send_password_reset_otp",
        side_effect=lambda to, otp: captured.update(otp=otp),
    ):
        client.post("/api/auth/forgot-password/send-otp", json={"email": admin_user.email})
    token = client.post(
        "/api/auth/forgot-password/verify-otp",
        json={"email": admin_user.email, "otp": captured["otp"]},
    ).json()["reset_token"]
    weak = client.post("/api/auth/forgot-password/reset", json={"reset_token": token, "new_password": "onlyletters"})
    assert weak.status_code == 400
    assert "one letter and one number" in weak.json()["detail"]
    # The code is not used up by a refused password; a strong one still works.
    strong = client.post("/api/auth/forgot-password/reset", json={"reset_token": token, "new_password": "Stronger2026"})
    assert strong.status_code == 200, strong.text
