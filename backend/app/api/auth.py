from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.security import (
    clear_auth_cookies,
    hash_password,
    hash_token,
    login_limiter,
    new_token,
    session_expiry,
    set_csrf_cookie,
    set_session_cookie,
    utcnow,
    verify_password,
)
from app.db.session import get_db
from app.models.entities import AuthSession, User
from app.schemas.auth import CsrfOut, ForgotIn, LoginRequest, PasswordChangeIn, ResetIn, UserOut


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        must_change_password=bool(user.must_change_password),
    )

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"{request.client.host if request.client else 'unknown'}:{payload.email.lower()}"
    if login_limiter.too_many(key):
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")
    user = db.query(User).filter(User.email == payload.email.lower()).one_or_none()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        login_limiter.record_failure(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    login_limiter.clear(key)
    raw = new_token(32)
    csrf = new_token(24)
    db.add(
        AuthSession(
            token_hash=hash_token(raw),
            user_id=user.id,
            expires_at=session_expiry(),
            csrf_token=csrf,
        )
    )
    db.commit()
    set_session_cookie(response, raw)
    set_csrf_cookie(response, csrf)
    return _user_out(user)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = getattr(request.state, "auth_session", None)
    if session is not None:
        session.revoked_at = utcnow()
        db.commit()
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return _user_out(user)


@router.post("/password")
def change_password(payload: PasswordChangeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    db.commit()
    return {"ok": True}


@router.post("/forgot")
def forgot(payload: ForgotIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import queue_account_email, resend_allowed

    message = "If that email belongs to an active account, a password reset message will be sent."
    user = db.query(User).filter(User.email == payload.email.lower().strip()).one_or_none()
    if user is not None and user.is_active and resend_allowed(db, user.id, "RESET"):
        raw = issue_token(db, user, "RESET", hours=2)
        db.commit()
        queue_account_email(db, user, "RESET", raw, background_tasks)
    return {"ok": True, "message": message}


@router.post("/reset")
def reset_password(payload: ResetIn, db: Session = Depends(get_db)):
    from app.services.account_tokens import consume_token

    consume_token(db, payload.token.strip(), "RESET", payload.new_password)
    return {"ok": True}


@router.post("/activate")
def activate(payload: ResetIn, db: Session = Depends(get_db)):
    from app.services.account_tokens import consume_token

    consume_token(db, payload.token.strip(), "ACTIVATE", payload.new_password)
    return {"ok": True}


@router.get("/csrf", response_model=CsrfOut)
def csrf(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(settings.csrf_cookie_name) or new_token(24)
    set_csrf_cookie(response, token)
    raw_session = request.cookies.get(settings.session_cookie_name)
    if raw_session:
        session = db.query(AuthSession).filter(AuthSession.token_hash == hash_token(raw_session)).one_or_none()
        if session and session.revoked_at is None:
            session.csrf_token = token
            db.commit()
    return CsrfOut(csrf_token=token)
