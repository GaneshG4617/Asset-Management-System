"""Reusable user fixtures."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User


@pytest.fixture
def admin_user(db: Session) -> User:
    user = User(
        email="admin@test.com",
        full_name="Admin User",
        hashed_password=hash_password("AdminPass123!"),
        role="Admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def normal_user(db: Session) -> User:
    user = User(
        email="user@test.com",
        full_name="Normal User",
        hashed_password=hash_password("UserPass123!"),
        role="Admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def inactive_user(db: Session) -> User:
    user = User(
        email="inactive@test.com",
        full_name="Inactive User",
        hashed_password=hash_password("InactivePass123!"),
        role="Admin",
        is_active=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
