"""Reusable employee fixtures."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.orm import Session

from app.models.employee import Employee


@pytest.fixture
def employee_a(db: Session) -> Employee:
    emp = Employee(
        employee_code="EMP001",
        name="Alice Johnson",
        email="alice@company.com",
        department="Engineering",
        designation="Software Engineer",
        location="Mumbai",
        joining_date=date(2024, 1, 15),
        status="Active",
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp


@pytest.fixture
def employee_b(db: Session) -> Employee:
    emp = Employee(
        employee_code="EMP002",
        name="Bob Smith",
        email="bob@company.com",
        department="IT Support",
        designation="IT Executive",
        location="Pune",
        joining_date=date(2023, 6, 1),
        status="Active",
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp


@pytest.fixture
def employee_c(db: Session) -> Employee:
    emp = Employee(
        employee_code="EMP003",
        name="Carol Lee",
        email="carol@company.com",
        department="Engineering",
        designation="QA Engineer",
        location="Mumbai",
        joining_date=date(2024, 8, 1),
        status="Active",
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp


@pytest.fixture
def inactive_employee(db: Session) -> Employee:
    emp = Employee(
        employee_code="EMP999",
        name="Inactive Person",
        email="inactive.emp@company.com",
        department="HR",
        designation="Coordinator",
        location="Delhi",
        joining_date=date(2022, 1, 1),
        status="Inactive",
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp
