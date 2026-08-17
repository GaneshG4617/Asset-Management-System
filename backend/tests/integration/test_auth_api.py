"""API integration tests for authentication."""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.models.password_reset import PasswordResetOtp
from app.models.user import User
from app.services.mail import MailError
from app.services.password_reset import NOT_REGISTERED


@pytest.mark.integration
def test_valid_login(client: TestClient, admin_user: User):
    response = client.post(
        "/api/auth/login",
        data={"username": admin_user.email, "password": "AdminPass123!"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.integration
def test_invalid_password(client: TestClient, admin_user: User):
    response = client.post(
        "/api/auth/login",
        data={"username": admin_user.email, "password": "WrongPassword!"},
    )
    assert response.status_code == 401
    assert "Incorrect email or password" in response.json()["detail"]


@pytest.mark.integration
def test_invalid_email(client: TestClient, admin_user: User):
    response = client.post(
        "/api/auth/login",
        data={"username": "missing@test.com", "password": "AdminPass123!"},
    )
    assert response.status_code == 401


@pytest.mark.integration
def test_inactive_user_cannot_login(client: TestClient, inactive_user: User):
    response = client.post(
        "/api/auth/login",
        data={"username": inactive_user.email, "password": "InactivePass123!"},
    )
    assert response.status_code == 403
    assert "Inactive user" in response.json()["detail"]


@pytest.mark.integration
def test_access_protected_endpoint_with_valid_token(
    client: TestClient, auth_headers: dict, admin_user: User
):
    response = client.get("/api/auth/me", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["email"] == admin_user.email


@pytest.mark.integration
def test_access_protected_endpoint_without_token(client: TestClient):
    response = client.get("/api/auth/me")
    assert response.status_code == 401


@pytest.mark.integration
def test_access_protected_endpoint_with_invalid_token(client: TestClient):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )
    assert response.status_code == 401


@pytest.mark.integration
def test_change_password_successfully(client: TestClient, auth_headers: dict, admin_user: User):
    change = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={
            "current_password": "AdminPass123!",
            "new_password": "NewAdminPass456!",
        },
    )
    assert change.status_code == 200
    assert "Password updated" in change.json()["message"]

    old_login = client.post(
        "/api/auth/login",
        data={"username": admin_user.email, "password": "AdminPass123!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        data={"username": admin_user.email, "password": "NewAdminPass456!"},
    )
    assert new_login.status_code == 200


@pytest.mark.integration
def test_change_password_rejects_wrong_current(
    client: TestClient, auth_headers: dict
):
    response = client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={
            "current_password": "NotThePassword",
            "new_password": "Whatever123!",
        },
    )
    assert response.status_code == 400
    assert "Current password is incorrect" in response.json()["detail"]


@pytest.mark.integration
def test_forgot_password_check_unknown_email(client: TestClient):
    response = client.post(
        "/api/auth/forgot-password/check",
        json={"email": "missing@test.com"},
    )
    assert response.status_code == 404
    assert NOT_REGISTERED in response.json()["detail"]


@pytest.mark.integration
def test_forgot_password_check_inactive_email(client: TestClient, inactive_user: User):
    response = client.post(
        "/api/auth/forgot-password/check",
        json={"email": inactive_user.email},
    )
    assert response.status_code == 404
    assert NOT_REGISTERED in response.json()["detail"]


@pytest.mark.integration
def test_forgot_password_check_known_email(client: TestClient, admin_user: User):
    response = client.post(
        "/api/auth/forgot-password/check",
        json={"email": admin_user.email},
    )
    assert response.status_code == 200
    assert response.json()["exists"] is True


@pytest.mark.integration
def test_forgot_password_full_reset_then_login(client: TestClient, admin_user: User):
    captured: dict[str, str] = {}

    def fake_send(to: str, otp: str) -> None:
        captured["to"] = to
        captured["otp"] = otp

    with patch("app.services.password_reset.send_password_reset_otp", side_effect=fake_send):
        sent = client.post(
            "/api/auth/forgot-password/send-otp",
            json={"email": admin_user.email},
        )
        assert sent.status_code == 200
        assert captured["to"] == admin_user.email
        assert captured["otp"].isdigit() and len(captured["otp"]) == 6

        verified = client.post(
            "/api/auth/forgot-password/verify-otp",
            json={"email": admin_user.email, "otp": captured["otp"]},
        )
        assert verified.status_code == 200
        reset_token = verified.json()["reset_token"]
        assert reset_token

        reset = client.post(
            "/api/auth/forgot-password/reset",
            json={"reset_token": reset_token, "new_password": "FreshPass789!"},
        )
        assert reset.status_code == 200
        assert "Password updated" in reset.json()["message"]

    old_login = client.post(
        "/api/auth/login",
        data={"username": admin_user.email, "password": "AdminPass123!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        data={"username": admin_user.email, "password": "FreshPass789!"},
    )
    assert new_login.status_code == 200


@pytest.mark.integration
def test_forgot_password_wrong_otp(client: TestClient, admin_user: User):
    with patch("app.services.password_reset.send_password_reset_otp"):
        sent = client.post(
            "/api/auth/forgot-password/send-otp",
            json={"email": admin_user.email},
        )
        assert sent.status_code == 200

    response = client.post(
        "/api/auth/forgot-password/verify-otp",
        json={"email": admin_user.email, "otp": "000000"},
    )
    assert response.status_code == 400
    assert "Invalid or expired code" in response.json()["detail"]


@pytest.mark.integration
def test_forgot_password_expired_otp(client: TestClient, db, admin_user: User):
    record = PasswordResetOtp(
        email=admin_user.email,
        otp_hash=hash_password("123456"),
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        attempts=0,
    )
    db.add(record)
    db.commit()

    response = client.post(
        "/api/auth/forgot-password/verify-otp",
        json={"email": admin_user.email, "otp": "123456"},
    )
    assert response.status_code == 400
    assert "expired" in response.json()["detail"].lower()


@pytest.mark.integration
def test_forgot_password_resend_cooldown(client: TestClient, admin_user: User):
    with patch("app.services.password_reset.send_password_reset_otp"):
        first = client.post(
            "/api/auth/forgot-password/send-otp",
            json={"email": admin_user.email},
        )
        assert first.status_code == 200
        second = client.post(
            "/api/auth/forgot-password/send-otp",
            json={"email": admin_user.email},
        )
    assert second.status_code == 429
    assert "wait" in second.json()["detail"].lower()


@pytest.mark.integration
def test_forgot_password_send_otp_mail_failure(client: TestClient, admin_user: User):
    with patch(
        "app.services.password_reset.send_password_reset_otp",
        side_effect=MailError("SMTP down"),
    ):
        response = client.post(
            "/api/auth/forgot-password/send-otp",
            json={"email": admin_user.email},
        )
    assert response.status_code == 503
    assert "Unable to send reset email" in response.json()["detail"]


@pytest.mark.integration
def test_forgot_password_reset_rejects_access_token(
    client: TestClient, auth_headers: dict
):
    token = auth_headers["Authorization"].split(" ", 1)[1]
    response = client.post(
        "/api/auth/forgot-password/reset",
        json={"reset_token": token, "new_password": "Whatever123!"},
    )
    assert response.status_code == 400
    assert "Invalid or expired reset token" in response.json()["detail"]


@pytest.mark.integration
def test_health_ok_when_database_is_up(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "up"
