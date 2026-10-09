from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import hash_password, issue_user_token, revoke_user_tokens, verify_password
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordEmail,
    ForgotPasswordOtp,
    MessageOut,
    PasswordChange,
    PasswordChangedOut,
    PasswordReset,
    ResetTokenOut,
    Token,
    UserOut,
)
from app.services import password_reset
from app.services.rate_limit import (
    LOGIN_FAILURES_PER_CLIENT,
    LOGIN_FAILURES_PER_EMAIL,
    PASSWORD_RESET_PER_CLIENT,
    client_key,
    email_key,
    enforce,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

TOO_MANY_SIGN_INS = "Too many failed sign-in attempts."
TOO_MANY_RESETS = "Too many password reset requests."


@router.post("/login", response_model=Token)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    account = email_key(form_data.username)
    client = client_key(request)
    enforce(LOGIN_FAILURES_PER_EMAIL, account, TOO_MANY_SIGN_INS)
    enforce(LOGIN_FAILURES_PER_CLIENT, client, TOO_MANY_SIGN_INS)

    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        LOGIN_FAILURES_PER_EMAIL.hit(account)
        LOGIN_FAILURES_PER_CLIENT.hit(client)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    LOGIN_FAILURES_PER_EMAIL.reset(account)
    return Token(access_token=issue_user_token(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/change-password", response_model=PasswordChangedOut)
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
    # Signs out every other session; this one continues with the new token.
    revoke_user_tokens(current_user)
    db.commit()
    db.refresh(current_user)
    return PasswordChangedOut(message="Password updated", access_token=issue_user_token(current_user))


def _reset_throttle(request: Request) -> None:
    client = client_key(request)
    enforce(PASSWORD_RESET_PER_CLIENT, client, TOO_MANY_RESETS)
    PASSWORD_RESET_PER_CLIENT.hit(client)


@router.post("/forgot-password/send-otp", response_model=MessageOut)
def forgot_password_send_otp(
    request: Request,
    body: ForgotPasswordEmail,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Answer the same way for every address; only an active account receives a code."""
    _reset_throttle(request)
    email = str(body.email)
    otp = password_reset.request_otp(db, email)
    if otp is not None:
        background_tasks.add_task(password_reset.deliver_otp, email, otp)
    return MessageOut(message=password_reset.code_sent_message())


@router.post("/forgot-password/verify-otp", response_model=ResetTokenOut)
def forgot_password_verify_otp(request: Request, body: ForgotPasswordOtp, db: Session = Depends(get_db)):
    _reset_throttle(request)
    return password_reset.verify_otp(db, str(body.email), body.otp)


@router.post("/forgot-password/reset", response_model=MessageOut)
def forgot_password_reset(body: PasswordReset, db: Session = Depends(get_db)):
    return password_reset.reset_password(db, body.reset_token, body.new_password)
