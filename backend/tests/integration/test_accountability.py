"""Who did what: history records the signed-in account, and account activity is logged.
Also: accessories handed out on assignment are checked on return."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetHistory
from app.models.audit import AuditEvent
from app.models.employee import Employee
from app.models.user import User
from app.services.asset_health import sync_asset_health
from tests.conftest import TestingSessionLocal


def _events(db: Session, action: str | None = None) -> list[AuditEvent]:
    db.expire_all()
    query = db.query(AuditEvent).order_by(AuditEvent.id)
    if action:
        query = query.filter(AuditEvent.action == action)
    return query.all()


@pytest.mark.integration
def test_history_records_the_signed_in_account(
    client: TestClient, auth_headers: dict, admin_user: User, available_asset: Asset, employee_a: Employee, db: Session
):
    assigned = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "employee_id": employee_a.id, "assigned_date": "2025-07-01"},
    )
    assert assigned.status_code == 201, assigned.text
    db.expire_all()
    entry = db.query(AssetHistory).filter(AssetHistory.action == "ASSIGNED").one()
    assert entry.performed_by == admin_user.full_name
    assert entry.actor_email == admin_user.email

    history = client.get(f"/api/assets/{available_asset.id}", headers=auth_headers).json()["history"]
    assigned_row = next(h for h in history if h["action"] == "ASSIGNED")
    assert assigned_row["performed_by_email"] == admin_user.email


@pytest.mark.integration
def test_work_outside_a_request_has_no_account(db: Session, available_asset: Asset):
    sync_asset_health(db, [available_asset.id])
    available_asset.condition = "Damaged"
    db.commit()
    other = TestingSessionLocal()
    try:
        assert sync_asset_health(other, [available_asset.id]) == 1
    finally:
        other.close()
    db.expire_all()
    entry = db.query(AssetHistory).filter(AssetHistory.action == "HEALTH_CHANGED").one()
    assert entry.performed_by == "System"
    assert entry.actor_email is None


@pytest.mark.integration
def test_sign_in_activity_is_logged(client: TestClient, admin_user: User, db: Session):
    client.post("/api/auth/login", data={"username": admin_user.email, "password": "wrong-pass1"})
    client.post("/api/auth/login", data={"username": "ghost@test.com", "password": "whatever1"})
    ok = client.post("/api/auth/login", data={"username": admin_user.email, "password": "AdminPass123!"})
    token = ok.json()["access_token"]
    client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})

    events = [(e.action, e.target, e.actor_email, (e.details or {}).get("reason")) for e in _events(db)]
    assert events == [
        ("LOGIN_FAILED", admin_user.email, None, "wrong password"),
        ("LOGIN_FAILED", "ghost@test.com", None, "unknown email"),
        ("LOGIN_SUCCEEDED", admin_user.email, admin_user.email, None),
        ("LOGOUT", admin_user.email, admin_user.email, None),
    ]


@pytest.mark.integration
def test_account_changes_are_logged_with_who_and_what(
    client: TestClient, auth_headers: dict, admin_user: User, db: Session
):
    created = client.post(
        "/api/users",
        headers=auth_headers,
        json={
            "email": "clerk@test.com",
            "full_name": "Clerk",
            "password": "Ledger2026Key",
            "role": "User",
            "permissions": {"assets": "read"},
        },
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    client.put(f"/api/users/{user_id}", headers=auth_headers, json={"permissions": {"assets": "write"}})
    client.put(f"/api/users/{user_id}", headers=auth_headers, json={"is_active": False})
    client.delete(f"/api/users/{user_id}", headers=auth_headers)

    events = _events(db)
    account_events = [e for e in events if e.action.startswith("USER_")]
    assert [e.action for e in account_events] == ["USER_CREATED", "USER_UPDATED", "USER_UPDATED", "USER_DELETED"]
    assert all(e.actor_email == admin_user.email and e.target == "clerk@test.com" for e in account_events)
    assert account_events[1].details == {"permissions": {"from": {"assets": "read"}, "to": {"assets": "write"}}}
    assert account_events[2].details == {"is_active": {"from": True, "to": False}}


@pytest.mark.integration
def test_only_admins_can_read_the_activity_log(
    client: TestClient, auth_headers: dict, admin_user: User, user_with_permissions
):
    client.post("/api/auth/login", data={"username": admin_user.email, "password": "wrong-pass1"})
    rows = client.get("/api/users/activity", headers=auth_headers)
    assert rows.status_code == 200
    assert rows.json()[0]["action"] in {"LOGIN_SUCCEEDED", "LOGIN_FAILED"}

    user_with_permissions(email="plain@test.com", password="Plain2026Pass", permissions={"assets": "write"})
    plain = client.post("/api/auth/login", data={"username": "plain@test.com", "password": "Plain2026Pass"})
    headers = {"Authorization": f"Bearer {plain.json()['access_token']}"}
    assert client.get("/api/users/activity", headers=headers).status_code == 403


@pytest.mark.integration
def test_return_shows_accessories_that_were_issued_but_not_returned(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee, db: Session
):
    assigned = client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "employee_id": employee_a.id,
            "assigned_date": "2025-07-01",
            "accessories": {"charger": True, "bag": True, "mouse": False},
        },
    )
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["accessories"] == {"charger": True, "bag": True, "mouse": False}

    listed = client.get("/api/assets?status=ASSIGNED", headers=auth_headers).json()
    row = next(r for r in listed if r["id"] == available_asset.id)
    assert row["issued_accessories"] == {"charger": True, "bag": True, "mouse": False}

    returned = client.post(
        "/api/returns",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "return_date": "2025-07-10",
            "accessories": {"charger": True, "bag": False, "mouse": False},
        },
    )
    assert returned.status_code == 201, returned.text
    db.expire_all()
    entry = db.query(AssetHistory).filter(AssetHistory.action == "RETURNED").one()
    assert "Missing: Bag" in entry.description
    assert entry.metadata_json["missing_accessories"] == ["bag"]


@pytest.mark.integration
def test_reassign_hands_the_same_accessories_on(
    client: TestClient, auth_headers: dict, available_asset: Asset, employee_a: Employee, employee_b: Employee
):
    client.post(
        "/api/assignments",
        headers=auth_headers,
        json={
            "asset_id": available_asset.id,
            "employee_id": employee_a.id,
            "assigned_date": "2025-07-01",
            "accessories": {"charger": True},
        },
    )
    reassigned = client.post(
        "/api/reassign",
        headers=auth_headers,
        json={"asset_id": available_asset.id, "new_employee_id": employee_b.id, "reassignment_date": "2025-07-05"},
    )
    assert reassigned.status_code == 201, reassigned.text
    assert reassigned.json()["accessories"] == {"charger": True}
