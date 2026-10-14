from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import get_settings

settings = get_settings()

# HMAC with one allowed algorithm. The token header is not allowed to choose another,
# including "none", and the secret is never treated as a public key.
ALLOWED_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


RESET_TOKEN_PURPOSE = "password_reset"


def _algorithm() -> str:
    if settings.algorithm != ALLOWED_ALGORITHM:
        raise RuntimeError("Only HS256 tokens are supported.")
    return ALLOWED_ALGORITHM


def issue_user_token(user: Any) -> str:
    """Access token for a new server session, tied to the current token_version.

    The user row must already be committed. Activity cannot extend the absolute expiry.
    """
    from app.services.sessions import issue_user_token as open_session

    return open_session(user)


def revoke_user_tokens(db: Any, user: Any) -> None:
    """Make every token issued to this user before now invalid, and drop those sessions."""
    from app.services.sessions import revoke_user_sessions

    user.token_version = int(user.token_version or 0) + 1
    revoke_user_sessions(db, user.id)


def create_access_token(subject: str, extra: dict[str, Any] | None = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {"sub": subject, "exp": expire}
    if extra:
        payload.update(extra)
    token = jwt.encode(payload, settings.secret_key, algorithm=_algorithm())
    if not isinstance(token, str):
        raise RuntimeError("Token encoder did not return a string.")
    return token


def create_reset_token(email: str, otp_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.otp_expire_minutes)
    payload: dict[str, Any] = {
        "sub": email,
        "purpose": RESET_TOKEN_PURPOSE,
        "otp_id": otp_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_algorithm())


def decode_access_token(token: str) -> dict[str, Any] | None:
    if not isinstance(token, str) or token.count(".") != 2:
        return None
    try:
        algorithm = _algorithm()
    except RuntimeError:
        return None
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[algorithm],
            options={"require": ["exp", "sub"]},
        )
    except InvalidTokenError:
        return None
    if not isinstance(payload, dict):
        return None
    return payload
