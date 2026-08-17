from datetime import datetime, timedelta, timezone
import secrets

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    RESET_TOKEN_PURPOSE,
    create_reset_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.password_reset import PasswordResetOtp
from app.models.user import User
from app.services.mail import MailError, send_password_reset_otp

NOT_REGISTERED = "This email is not a registered login. Enter a valid login email."
INVALID_CODE = "Invalid or expired code."
EXPIRED_CODE = "This code has expired. Request a new one."
TOO_MANY_ATTEMPTS = "Too many incorrect attempts. Request a new code."
INVALID_TOKEN = "Invalid or expired reset token."
RESEND_WAIT = "Please wait before requesting another code."
MAIL_UNAVAILABLE = "Unable to send reset email. Check SMTP settings."
MAX_ATTEMPTS = 5


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def get_active_user(db: Session, email: str) -> User:
    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_REGISTERED)
    return user


def check_email(db: Session, email: str) -> dict[str, bool]:
    get_active_user(db, email)
    return {"exists": True}


def _latest_otp(db: Session, email: str) -> PasswordResetOtp | None:
    return (
        db.query(PasswordResetOtp)
        .filter(PasswordResetOtp.email == email)
        .order_by(PasswordResetOtp.created_at.desc(), PasswordResetOtp.id.desc())
        .first()
    )


def _latest_unused_otp(db: Session, email: str) -> PasswordResetOtp | None:
    return (
        db.query(PasswordResetOtp)
        .filter(PasswordResetOtp.email == email, PasswordResetOtp.used_at.is_(None))
        .order_by(PasswordResetOtp.created_at.desc(), PasswordResetOtp.id.desc())
        .first()
    )


def send_otp(db: Session, email: str) -> dict[str, str]:
    settings = get_settings()
    get_active_user(db, email)
    now = _utcnow()

    latest = _latest_otp(db, email)
    if latest is not None:
        elapsed = (now - _as_utc(latest.created_at)).total_seconds()
        if elapsed < settings.otp_resend_seconds:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=RESEND_WAIT)

    unused = (
        db.query(PasswordResetOtp)
        .filter(PasswordResetOtp.email == email, PasswordResetOtp.used_at.is_(None))
        .all()
    )
    for row in unused:
        row.used_at = now

    otp = f"{secrets.randbelow(1_000_000):06d}"
    record = PasswordResetOtp(
        email=email,
        otp_hash=hash_password(otp),
        expires_at=now + timedelta(minutes=settings.otp_expire_minutes),
        attempts=0,
    )
    db.add(record)
    db.flush()
    try:
        send_password_reset_otp(email, otp)
    except MailError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=MAIL_UNAVAILABLE,
        ) from exc
    db.commit()
    return {"message": "OTP sent"}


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

    user = get_active_user(db, email)
    user.hashed_password = hash_password(new_password)
    record.used_at = now
    db.commit()
    return {"message": "Password updated"}
