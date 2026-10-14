"""The HR spreadsheet only adds employees, only when an Admin asks, and never overwrites."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.import_employees import main as import_command
from app.models.employee import Employee
from app.seed import run_seed
from app.services.employee_import import apply_employee_import, plan_employee_import

HEADER = ["#", "Code", "Name", "Joining", "Work email", "Personal email", "Designation", "Department", "Location"]


def _sheet(tmp_path: Path, rows: list[list[object]]) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.append(HEADER)
    for row in rows:
        ws.append(row)
    path = tmp_path / "Active Employee.xlsx"
    wb.save(path)
    return path


@pytest.fixture
def inactive_existing(db: Session) -> Employee:
    emp = Employee(
        employee_code="EMP001",
        name="Asha Rao",
        email="asha@company.com",
        department="Finance",
        designation="Analyst",
        location="Pune",
        status="Inactive",
        joining_date=None,
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp


@pytest.mark.integration
def test_preview_changes_nothing(db: Session, tmp_path: Path, inactive_existing: Employee):
    path = _sheet(
        tmp_path,
        [
            [1, "EMP001", "Asha Rao", "01 Jan 2024", "asha@company.com", None, "Analyst", "Technical", "Mumbai"],
            [2, "EMP002", "Ravi Kumar", "05 Feb 2024", "ravi@company.com", None, "Engineer", "Technical", "Mumbai"],
        ],
    )
    plan = plan_employee_import(db, path)

    assert [row["employee_code"] for row in plan.to_add] == ["EMP002"]
    assert [(e.employee_code, d) for e, d in plan.joining_dates] == [("EMP001", date(2024, 1, 1))]
    assert {(key, app, sheet) for _, key, app, sheet in plan.differences} == {
        ("department", "Finance", "Technical"),
        ("location", "Pune", "Mumbai"),
    }
    db.expire_all()
    assert db.query(Employee).count() == 1


@pytest.mark.integration
def test_apply_adds_new_people_and_never_overwrites_existing(
    db: Session, tmp_path: Path, inactive_existing: Employee
):
    path = _sheet(
        tmp_path,
        [
            [1, "EMP001", "Asha Rao", "01 Jan 2024", "asha@company.com", None, "Manager", "Technical", "Mumbai"],
            [2, "EMP002", "Ravi Kumar", "05 Feb 2024", "ravi@company.com", None, "Engineer", "Technical", "Mumbai"],
        ],
    )
    result = apply_employee_import(db, plan_employee_import(db, path))
    assert result == {"added": 1, "joining_dates": 1}

    db.expire_all()
    asha = db.query(Employee).filter(Employee.employee_code == "EMP001").one()
    # Status and every detail edited in the app stay; only the missing joining date is filled.
    assert asha.status == "Inactive"
    assert (asha.department, asha.designation, asha.location) == ("Finance", "Analyst", "Pune")
    assert asha.joining_date == date(2024, 1, 1)
    ravi = db.query(Employee).filter(Employee.employee_code == "EMP002").one()
    assert ravi.status == "Active"

    # Running it again adds nothing.
    assert apply_employee_import(db, plan_employee_import(db, path)) == {"added": 0, "joining_dates": 0}


@pytest.mark.integration
def test_conflicting_and_duplicate_rows_are_skipped(db: Session, tmp_path: Path, inactive_existing: Employee):
    db.add(
        Employee(
            employee_code="EMP050",
            name="Other Person",
            email="other@company.com",
            department="HR",
            designation="Lead",
            location="Pune",
            status="Active",
        )
    )
    db.commit()
    path = _sheet(
        tmp_path,
        [
            [1, "EMP001", "Asha Rao", None, "other@company.com", None, "Analyst", "Finance", "Pune"],
            [2, "EMP003", "New One", None, "new@company.com", None, "Engineer", "Technical", "Pune"],
            [3, "EMP003", "New One Again", None, "new2@company.com", None, "Engineer", "Technical", "Pune"],
        ],
    )
    plan = plan_employee_import(db, path)
    assert [row["employee_code"] for row in plan.to_add] == ["EMP003"]
    assert len(plan.skipped) == 2


@pytest.mark.integration
def test_startup_never_reads_the_spreadsheet(db: Session, monkeypatch, tmp_path: Path):
    path = _sheet(tmp_path, [[1, "EMP009", "Sheet Only", None, "sheet@company.com", None, "Staff", "IT", "Pune"]])
    monkeypatch.setattr("app.services.employee_import.default_workbook_path", lambda: path)
    run_seed(db, with_demo=False)
    assert db.query(Employee).filter(Employee.employee_code == "EMP009").first() is None


@pytest.mark.integration
def test_command_previews_by_default_and_writes_only_with_apply(
    db: Session, tmp_path: Path, monkeypatch, capsys
):
    from tests.conftest import TestingSessionLocal

    monkeypatch.setattr("app.import_employees.SessionLocal", TestingSessionLocal)
    path = _sheet(tmp_path, [[1, "EMP010", "Command Test", None, "cmd@company.com", None, "Staff", "IT", "Pune"]])

    assert import_command(["--file", str(path)]) == 0
    assert "Preview only. Nothing was changed." in capsys.readouterr().out
    db.expire_all()
    assert db.query(Employee).filter(Employee.employee_code == "EMP010").first() is None

    assert import_command(["--file", str(path), "--apply"]) == 0
    assert "added 1 employee(s)" in capsys.readouterr().out
    db.expire_all()
    assert db.query(Employee).filter(Employee.employee_code == "EMP010").one().status == "Active"

    assert import_command(["--file", str(tmp_path / "missing.xlsx")]) == 1


@pytest.mark.integration
def test_seed_works_on_a_fresh_database_and_twice(db: Session):
    """Each asset type is created once, even on an empty database, and a restart adds nothing."""
    from app.models.asset import AssetType

    run_seed(db, with_demo=False)
    first = db.query(AssetType).count()
    run_seed(db, with_demo=False)
    assert db.query(AssetType).count() == first
    assert db.query(AssetType).filter(AssetType.code == "ADAPTER").count() == 1
