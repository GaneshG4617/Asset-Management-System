from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.exc import MultipleResultsFound
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.identity import normalize_email
from app.core.passwords import password_problem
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
from app.services import audit, password_reset
from app.services.rate_limit import (
    LOGIN_FAILURES_PER_ACCOUNT_AND_CLIENT,
    LOGIN_FAILURES_PER_CLIENT,
    LOGIN_FAILURES_PER_EMAIL,
    PASSWORD_RESET_PER_CLIENT,
    client_key,
    email_key,
    enforce,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

TOO_MANY_SIGN_INS = "Too many failed sign-in attempts."
# Checked when the email is unknown, so a wrong email takes as long as a wrong password
# and the response time does not reveal which emails have accounts.
_TIMING_HASH = hash_password("timing-equaliser-not-a-real-password")
TOO_MANY_RESETS = "Too many password reset requests."


@router.post("/login", response_model=Token)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    account = email_key(form_data.username)
    client = client_key(request)
    account_here = f"{account}|{client}"
    try:
        enforce(LOGIN_FAILURES_PER_ACCOUNT_AND_CLIENT, account_here, TOO_MANY_SIGN_INS)
        enforce(LOGIN_FAILURES_PER_CLIENT, client, TOO_MANY_SIGN_INS)
    except HTTPException:
        audit.record_event(db, audit.LOGIN_BLOCKED, target=account, actor_email="", client=client, commit=True)
        raise

    user = None
    try:
        user = db.query(User).filter(func.lower(User.email) == account).one_or_none()
    except MultipleResultsFound:
        user = None
    password_ok = verify_password(form_data.password, user.hashed_password if user else _TIMING_HASH)
    if not user or not password_ok:
        LOGIN_FAILURES_PER_ACCOUNT_AND_CLIENT.hit(account_here)
        LOGIN_FAILURES_PER_CLIENT.hit(client)
        audit.record_event(
            db,
            audit.LOGIN_FAILED,
            target=account,
            actor_email="",
            details={"reason": "unknown email" if not user else "wrong password"},
            client=client,
            commit=True,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    if not user.is_active:
        audit.record_event(
            db, audit.LOGIN_FAILED, target=user.email, actor_email="", details={"reason": "inactive"}, client=client, commit=True
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    LOGIN_FAILURES_PER_ACCOUNT_AND_CLIENT.reset(account_here)
    LOGIN_FAILURES_PER_CLIENT.reset(client)
    audit.record_event(db, audit.LOGIN_SUCCEEDED, target=user.email, actor_email=user.email, client=client, commit=True)
    return Token(access_token=issue_user_token(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/session/touch", status_code=204)
def touch_session(current_user: User = Depends(get_current_user)):
    """Record real user activity. Background reloads do not call this."""
    return Response(status_code=204)


@router.post("/logout", status_code=204)
def logout(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """End the session on the server, not just in the browser.

    Every token issued to this account so far stops working, on every device, so a
    token copied from a shared PC is useless after the owner logs out.
    """
    revoke_user_tokens(db, current_user)
    audit.record_event(db, audit.LOGOUT, target=current_user.email, actor_email=current_user.email)
    db.commit()
    return Response(status_code=204)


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
    problem = password_problem(body.new_password, current_user.email)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    current_user.hashed_password = hash_password(body.new_password)
    # Signs out every other session; this one continues with the new token.
    revoke_user_tokens(db, current_user)
    audit.record_event(db, audit.PASSWORD_CHANGED, target=current_user.email, actor_email=current_user.email)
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
