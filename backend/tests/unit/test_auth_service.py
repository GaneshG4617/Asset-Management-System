"""Unit tests for authentication helpers and password flows."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.core.security import (
    RESET_TOKEN_PURPOSE,
    create_access_token,
    create_reset_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User


@pytest.mark.unit
def test_hash_and_verify_password():
    hashed = hash_password("Secret123!")
    assert hashed != "Secret123!"
    assert verify_password("Secret123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


@pytest.mark.unit
def test_create_and_decode_access_token():
    token = create_access_token(subject="admin@test.com", extra={"role": "Admin"})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "admin@test.com"
    assert payload["role"] == "Admin"


@pytest.mark.unit
def test_decode_invalid_token_returns_none():
    assert decode_access_token("not.a.valid.token") is None


@pytest.mark.unit
def test_create_and_decode_reset_token():
    token = create_reset_token(email="admin@test.com", otp_id=42)
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "admin@test.com"
    assert payload["purpose"] == RESET_TOKEN_PURPOSE
    assert payload["otp_id"] == 42


@pytest.mark.unit
def test_inactive_user_flag(db: Session, inactive_user: User):
    assert inactive_user.is_active is False
    assert verify_password("InactivePass123!", inactive_user.hashed_password) is True
