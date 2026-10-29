from datetime import datetime, timedelta, timezone
import logging
import secrets

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    RESET_TOKEN_PURPOSE,
    create_reset_token,
    decode_access_token,
    hash_password,
    revoke_user_tokens,
    verify_password,
)
from app.core.identity import normalize_email
from app.core.passwords import password_problem
from app.models.password_reset import PasswordResetOtp
from app.services.audit import PASSWORD_RESET, record_event
from app.models.user import User
from app.services.mail import MailError, mail_configured, send_password_reset_otp
from app.services.rate_limit import AttemptLimiter

logger = logging.getLogger(__name__)

INVALID_CODE = "Invalid or expired code."
EXPIRED_CODE = "This code has expired. Request a new one."
TOO_MANY_ATTEMPTS = "Too many incorrect attempts. Request a new code."
INVALID_TOKEN = "Invalid or expired reset token."
RESEND_WAIT = "Please wait before requesting another code."
MAIL_UNAVAILABLE = "Password reset by email is not available right now. Contact an Admin."
UNKNOWN_ACCOUNT = "No account exists for this email."
INACTIVE_ACCOUNT = "This account is not active. Contact an Admin."
MAX_ATTEMPTS = 5


def code_sent_message() -> str:
    minutes = get_settings().otp_expire_minutes
    return (
        "A 6-digit code has been sent to this email. "
        f"The code expires in {minutes} minutes."
    )


# One code request per address per resend window, applied to every address alike.
RESEND_PER_EMAIL = AttemptLimiter(max_attempts=1, window_seconds=get_settings().otp_resend_seconds)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _user_for_email(db: Session, email: str) -> User | None:
    folded = normalize_email(email)
    matches = db.query(User).filter(func.lower(User.email) == folded).all()
    if len(matches) != 1:
        return None
    return matches[0]


def _active_user(db: Session, email: str) -> User | None:
    user = _user_for_email(db, email)
    return user if user is not None and user.is_active else None


def _latest_unused_otp(db: Session, email: str) -> PasswordResetOtp | None:
    return (
        db.query(PasswordResetOtp)
        .filter(PasswordResetOtp.email == email, PasswordResetOtp.used_at.is_(None))
        .order_by(PasswordResetOtp.created_at.desc(), PasswordResetOtp.id.desc())
        .first()
    )


def request_otp(db: Session, email: str) -> str:
    """Create a reset code for an active account and return it for delivery.

    Unknown emails and inactive accounts do not receive a code and are told so.
    """
    user = _user_for_email(db, email)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=UNKNOWN_ACCOUNT)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INACTIVE_ACCOUNT)
    if not mail_configured():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=MAIL_UNAVAILABLE)
    key = email.strip().casefold()
    if RESEND_PER_EMAIL.retry_after(key):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=RESEND_WAIT)
    RESEND_PER_EMAIL.hit(key)

    settings = get_settings()
    now = _utcnow()
    unused = (
        db.query(PasswordResetOtp)
        .filter(PasswordResetOtp.email == email, PasswordResetOtp.used_at.is_(None))
        .all()
    )
    for row in unused:
        row.used_at = now

    otp = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        PasswordResetOtp(
            email=email,
            otp_hash=hash_password(otp),
            expires_at=now + timedelta(minutes=settings.otp_expire_minutes),
            attempts=0,
        )
    )
    db.commit()
    return otp


def deliver_otp(email: str, otp: str) -> None:
    """Send the code after the response, so a real account answers no slower than an unknown one."""
    try:
        send_password_reset_otp(email, otp)
    except MailError:
        logger.exception("Could not send the password reset code to %s", email)


def verify_otp(db: Session, email: str, otp: str) -> dict[str, str]:
    record = _latest_unused_otp(db, email)
    if record is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_CODE)

    now = _utcnow()
    if _as_utc(record.expires_at) < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=EXPIRED_CODE)
    if record.attempts >= MAX_ATTEMPTS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=TOO_MANY_ATTEMPTS)
    if not verify_password(otp.strip(), record.otp_hash):
        record.attempts += 1
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_CODE)

    return {
        "reset_token": create_reset_token(email, record.id),
        "message": "OTP verified",
    }


def reset_password(db: Session, reset_token: str, new_password: str) -> dict[str, str]:
    payload = decode_access_token(reset_token)
    if not payload or payload.get("purpose") != RESET_TOKEN_PURPOSE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_TOKEN)

    email = payload.get("sub")
    otp_id = payload.get("otp_id")
    if not isinstance(email, str) or not isinstance(otp_id, int):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_TOKEN)

    record = db.query(PasswordResetOtp).filter(PasswordResetOtp.id == otp_id).first()
    now = _utcnow()
    if record is None or record.email != email or record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_TOKEN)
    if _as_utc(record.expires_at) < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=EXPIRED_CODE)

    user = _active_user(db, email)
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_TOKEN)
    problem = password_problem(new_password, email)
    if problem:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=problem)
    user.hashed_password = hash_password(new_password)
    record_event(db, PASSWORD_RESET, target=email, actor_email=email, details={"by": "emailed code"})
    # Anyone holding an old session (for example the person who knew the old password) is signed out.
    revoke_user_tokens(db, user)
    record.used_at = now
    db.commit()
    return {"message": "Password updated"}
