from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings

settings = get_settings()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


RESET_TOKEN_PURPOSE = "password_reset"


def issue_user_token(user: Any) -> str:
    """Access token for a user, tied to the current token_version."""
    return create_access_token(
        subject=user.email,
        extra={"role": user.role, "tv": int(user.token_version or 0)},
    )


def revoke_user_tokens(user: Any) -> None:
    """Make every token issued to this user before now invalid."""
    user.token_version = int(user.token_version or 0) + 1


def create_access_token(subject: str, extra: dict[str, Any] | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {"sub": subject, "exp": expire}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_reset_token(email: str, otp_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.otp_expire_minutes)
    payload: dict[str, Any] = {
        "sub": email,
        "purpose": RESET_TOKEN_PURPOSE,
        "otp_id": otp_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except JWTError:
        return None
