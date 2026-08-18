"""API integration tests for admin user management and module access."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.user import User
from tests.fixtures.users import _login_headers


@pytest.mark.integration
def test_admin_can_create_user(client: TestClient, auth_headers: dict, admin_user: User):
    created = client.post(
        "/api/users",
        headers=auth_headers,
        json={
            "email": "viewer@test.com",
            "full_name": "Viewer User",
            "password": "ViewerPass123!",
            "permissions": {"employees": "read", "assets": "write"},
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["role"] == "User"
    assert body["permissions"]["employees"] == "read"
    assert body["permissions"]["assets"] == "write"

    listed = client.get("/api/users", headers=auth_headers)
    assert listed.status_code == 200
    emails = [row["email"] for row in listed.json()]
    assert admin_user.email in emails
    assert "viewer@test.com" in emails


@pytest.mark.integration
def test_user_cannot_create_account(client: TestClient, user_with_permissions):
    user = user_with_permissions(permissions={"employees": "write"})
    headers = _login_headers(client, user.email, "UserPass123!")
    response = client.post(
        "/api/users",
        headers=headers,
        json={
            "email": "other@test.com",
            "full_name": "Other",
            "password": "OtherPass123!",
            "permissions": {"employees": "read"},
        },
    )
    assert response.status_code == 403
    assert "Admin access required" in response.json()["detail"]


@pytest.mark.integration
def test_readonly_employees_user_cannot_write(client: TestClient, user_with_permissions):
    user = user_with_permissions(permissions={"employees": "read"})
    headers = _login_headers(client, user.email, "UserPass123!")

    listed = client.get("/api/employees", headers=headers)
    assert listed.status_code == 200

    created = client.post(
        "/api/employees",
        headers=headers,
        json={
            "employee_code": "EMP999",
            "name": "Blocked User",
            "email": "blocked@company.com",
            "department": "IT",
            "designation": "Staff",
            "location": "Pune",
            "status": "Active",
        },
    )
    assert created.status_code == 403
    assert "write access" in created.json()["detail"]


@pytest.mark.integration
def test_user_without_assets_permission_cannot_list_assets(
    client: TestClient, user_with_permissions
):
    user = user_with_permissions(permissions={"employees": "read"})
    headers = _login_headers(client, user.email, "UserPass123!")
    response = client.get("/api/assets", headers=headers)
    assert response.status_code == 403
    assert "read access" in response.json()["detail"]


@pytest.mark.integration
def test_admin_has_full_access_with_empty_permissions(
    client: TestClient, auth_headers: dict, admin_user: User
):
    assert admin_user.permissions == {}
    response = client.get("/api/employees", headers=auth_headers)
    assert response.status_code == 200
    me = client.get("/api/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["role"] == "Admin"
    assert me.json()["permissions"] == {}


@pytest.mark.integration
def test_cannot_deactivate_last_admin(client: TestClient, auth_headers: dict, admin_user: User):
    response = client.put(
        f"/api/users/{admin_user.id}",
        headers=auth_headers,
        json={"is_active": False},
    )
    assert response.status_code == 400
    assert "last Admin" in response.json()["detail"]


@pytest.mark.integration
def test_write_includes_read(client: TestClient, user_with_permissions):
    user = user_with_permissions(permissions={"employees": "write"})
    headers = _login_headers(client, user.email, "UserPass123!")
    listed = client.get("/api/employees", headers=headers)
    assert listed.status_code == 200
    created = client.post(
        "/api/employees",
        headers=headers,
        json={
            "employee_code": "EMP888",
            "name": "Writer User",
            "email": "writer@company.com",
            "department": "IT",
            "designation": "Staff",
            "location": "Pune",
            "status": "Active",
        },
    )
    assert created.status_code == 201, created.text
