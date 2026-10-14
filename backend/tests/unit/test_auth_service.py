"""Unit tests for authentication helpers and password flows."""

from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    RESET_TOKEN_PURPOSE,
    create_access_token,
    create_reset_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User


def _segment(value: dict) -> str:
    raw = json.dumps(value, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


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
    assert decode_access_token("") is None
    assert decode_access_token("onlyone") is None


@pytest.mark.unit
def test_access_token_keeps_the_token_version_claim():
    token = create_access_token(subject="admin@test.com", extra={"role": "Admin", "tv": 4})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["tv"] == 4
    assert "iat" not in payload


@pytest.mark.unit
def test_expired_token_is_rejected():
    secret = get_settings().secret_key
    token = jwt.encode(
        {"sub": "admin@test.com", "exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
        secret,
        algorithm="HS256",
    )
    assert decode_access_token(token) is None


@pytest.mark.unit
def test_tampered_signature_is_rejected():
    token = create_access_token(subject="admin@test.com")
    head, body, signature = token.split(".")
    flipped = ("A" if signature[:1] != "A" else "B") + signature[1:]
    assert decode_access_token(f"{head}.{body}.{flipped}") is None


@pytest.mark.unit
def test_unsigned_and_other_algorithms_are_rejected():
    unsigned = f"{_segment({'alg': 'none', 'typ': 'JWT'})}.{_segment({'sub': 'admin@test.com', 'exp': 9999999999})}."
    assert decode_access_token(unsigned) is None
    confused = f"{_segment({'alg': 'RS256', 'typ': 'JWT'})}.{_segment({'sub': 'admin@test.com', 'exp': 9999999999})}.sig"
    assert decode_access_token(confused) is None


@pytest.mark.unit
def test_token_signed_with_another_secret_is_rejected():
    token = jwt.encode(
        {"sub": "admin@test.com", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "a-different-secret-that-is-not-the-server-key",
        algorithm="HS256",
    )
    assert decode_access_token(token) is None


@pytest.mark.unit
def test_non_hs256_configuration_cannot_issue_or_accept_tokens(monkeypatch):
    from app.core import security

    monkeypatch.setattr(security.settings, "algorithm", "none")
    with pytest.raises(RuntimeError):
        create_access_token("admin@test.com")
    assert decode_access_token("a.b.c") is None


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
