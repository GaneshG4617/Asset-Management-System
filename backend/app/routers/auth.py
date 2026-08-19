from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import (
    EmailExistsOut,
    ForgotPasswordEmail,
    ForgotPasswordOtp,
    MessageOut,
    PasswordChange,
    PasswordReset,
    ResetTokenOut,
    Token,
    UserOut,
)
from app.services import password_reset

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    token = create_access_token(subject=user.email, extra={"role": user.role})
    return Token(access_token=token)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/change-password")
def change_password(
    body: PasswordChange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=400, detail="New password must be different from the current password")
    current_user.hashed_password = hash_password(body.new_password)
    db.commit()
    return {"message": "Password updated"}


@router.post("/forgot-password/check", response_model=EmailExistsOut)
def forgot_password_check(body: ForgotPasswordEmail, db: Session = Depends(get_db)):
    return password_reset.check_email(db, str(body.email))


@router.post("/forgot-password/send-otp", response_model=MessageOut)
def forgot_password_send_otp(body: ForgotPasswordEmail, db: Session = Depends(get_db)):
    return password_reset.send_otp(db, str(body.email))


@router.post("/forgot-password/verify-otp", response_model=ResetTokenOut)
def forgot_password_verify_otp(body: ForgotPasswordOtp, db: Session = Depends(get_db)):
    return password_reset.verify_otp(db, str(body.email), body.otp)


@router.post("/forgot-password/reset", response_model=MessageOut)
def forgot_password_reset(body: PasswordReset, db: Session = Depends(get_db)):
    return password_reset.reset_password(db, body.reset_token, body.new_password)
