"""API integration tests for employees."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetHistory
from app.models.employee import Employee
from app.services.history import append_history


@pytest.mark.integration
def test_create_and_list_employee(client: TestClient, auth_headers: dict):
    created = client.post(
        "/api/employees",
        headers=auth_headers,
        json={
            "employee_code": "EMP100",
            "name": "Carol White",
            "email": "carol@company.com",
            "department": "Finance",
            "designation": "Analyst",
            "location": "Mumbai",
            "joining_date": "2024-03-01",
            "status": "Active",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["employee_code"] == "EMP100"

    listed = client.get("/api/employees", headers=auth_headers)
    assert listed.status_code == 200
    assert any(e["email"] == "carol@company.com" for e in listed.json())


@pytest.mark.integration
def test_create_employee_requires_code(client: TestClient, auth_headers: dict):
    response = client.post(
        "/api/employees",
        headers=auth_headers,
        json={
            "name": "No Code",
            "email": "nocode@company.com",
            "department": "IT",
            "designation": "Eng",
            "location": "Pune",
        },
    )
    assert response.status_code == 422


@pytest.mark.integration
def test_duplicate_employee_email_rejected(
    client: TestClient, auth_headers: dict, employee_a: Employee
):
    response = client.post(
        "/api/employees",
        headers=auth_headers,
        json={
            "employee_code": "EMPCLONE",
            "name": "Clone",
            "email": employee_a.email,
            "department": "IT",
            "designation": "Eng",
            "location": "Pune",
        },
    )
    assert response.status_code == 400
    assert "Email already exists" in response.json()["detail"]


@pytest.mark.integration
def test_get_and_update_employee(
    client: TestClient, auth_headers: dict, employee_a: Employee
):
    detail = client.get(f"/api/employees/{employee_a.id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["employee_code"] == "EMP001"

    updated = client.put(
        f"/api/employees/{employee_a.id}",
        headers=auth_headers,
        json={"department": "Platform", "status": "Active"},
    )
    assert updated.status_code == 200
    assert updated.json()["department"] == "Platform"


@pytest.mark.integration
def test_get_nonexistent_employee(client: TestClient, auth_headers: dict):
    response = client.get("/api/employees/99999", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.integration
def test_cannot_set_inactive_when_assigned(
    client: TestClient, auth_headers: dict, employee_a: Employee, assigned_asset
):
    response = client.put(
        f"/api/employees/{employee_a.id}",
        headers=auth_headers,
        json={"status": "Inactive"},
    )
    assert response.status_code == 400
    assert "assigned assets" in response.json()["detail"]
    listed = client.get("/api/employees", headers=auth_headers)
    match = next(e for e in listed.json() if e["id"] == employee_a.id)
    assert match["status"] == "Active"


@pytest.mark.integration
def test_can_update_other_fields_when_assigned(
    client: TestClient, auth_headers: dict, employee_a: Employee, assigned_asset
):
    response = client.put(
        f"/api/employees/{employee_a.id}",
        headers=auth_headers,
        json={"department": "Platform", "status": "Active"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["department"] == "Platform"
    assert response.json()["status"] == "Active"


@pytest.mark.integration
def test_can_set_inactive_when_unassigned(
    client: TestClient, auth_headers: dict, employee_b: Employee
):
    response = client.put(
        f"/api/employees/{employee_b.id}",
        headers=auth_headers,
        json={"status": "Inactive"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "Inactive"


@pytest.mark.integration
def test_delete_employee(client: TestClient, auth_headers: dict, inactive_employee: Employee):
    response = client.delete(f"/api/employees/{inactive_employee.id}", headers=auth_headers)
    assert response.status_code == 204
    listed = client.get("/api/employees", headers=auth_headers)
    assert all(e["id"] != inactive_employee.id for e in listed.json())


@pytest.mark.integration
def test_delete_employee_blocked_when_active(
    client: TestClient, auth_headers: dict, employee_b: Employee
):
    response = client.delete(f"/api/employees/{employee_b.id}", headers=auth_headers)
    assert response.status_code == 400
    assert "Inactive" in response.json()["detail"]


@pytest.mark.integration
def test_delete_employee_blocked_when_assigned(
    client: TestClient, auth_headers: dict, employee_a: Employee, assigned_asset
):
    response = client.delete(f"/api/employees/{employee_a.id}", headers=auth_headers)
    assert response.status_code == 400
    assert "Return all assigned assets" in response.json()["detail"]


@pytest.mark.integration
def test_delete_employee_blocked_when_assigned_even_if_inactive(
    client: TestClient, auth_headers: dict, db: Session, employee_a: Employee, assigned_asset
):
    employee_a.status = "Inactive"
    db.commit()
    response = client.delete(f"/api/employees/{employee_a.id}", headers=auth_headers)
    assert response.status_code == 400
    assert "Return all assigned assets" in response.json()["detail"]


@pytest.mark.integration
def test_delete_employee_with_immutable_history(
    client: TestClient,
    auth_headers: dict,
    db: Session,
    employee_b: Employee,
    available_asset: Asset,
):
    db.execute(
        text(
            """
            CREATE OR REPLACE FUNCTION prevent_history_mutation()
            RETURNS TRIGGER AS $$
            BEGIN
                RAISE EXCEPTION 'asset_history is immutable — append new events only';
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    db.execute(text("DROP TRIGGER IF EXISTS trg_asset_history_no_update ON asset_history"))
    db.execute(
        text(
            """
            CREATE TRIGGER trg_asset_history_no_update
            BEFORE UPDATE ON asset_history
            FOR EACH ROW EXECUTE PROCEDURE prevent_history_mutation()
            """
        )
    )
    append_history(
        db,
        asset_id=available_asset.id,
        action="ASSIGNED",
        description=f"Assigned to {employee_b.name} ({employee_b.employee_code})",
        performed_by="Admin User",
        to_employee_id=employee_b.id,
    )
    employee_b.status = "Inactive"
    db.commit()
    try:
        response = client.delete(f"/api/employees/{employee_b.id}", headers=auth_headers)
        assert response.status_code == 204, response.text
        listed = client.get("/api/employees", headers=auth_headers)
        assert all(e["id"] != employee_b.id for e in listed.json())

        leftover = db.query(AssetHistory).filter(AssetHistory.asset_id == available_asset.id).all()
        assert leftover
        assert all(row.to_employee_id != employee_b.id for row in leftover)
    finally:
        db.execute(text("DROP TRIGGER IF EXISTS trg_asset_history_no_update ON asset_history"))
        db.commit()


@pytest.mark.integration
def test_employees_require_auth(client: TestClient):
    assert client.get("/api/employees").status_code == 401
