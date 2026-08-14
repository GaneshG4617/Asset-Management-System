"""API integration tests for authentication."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.user import User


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
def test_health_ok_when_database_is_up(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "up"
