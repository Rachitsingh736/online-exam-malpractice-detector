from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_token, optional_aware, utcnow
from app.db.session import get_db
from app.models.entities import AuthSession, User
from app.models.enums import UserRole

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _session_from_cookie(
    db: Session,
    session_token: Optional[str],
) -> AuthSession:
    if not session_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    session = db.query(AuthSession).filter(AuthSession.token_hash == hash_token(session_token)).one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    if session.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    expires = optional_aware(session.expires_at)
    if expires is None or expires < utcnow():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    return session


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    session_token: Optional[str] = Cookie(default=None, alias=settings.session_cookie_name),
    csrf_header: Optional[str] = Header(default=None, alias="X-CSRF-Token"),
) -> User:
    session = _session_from_cookie(db, session_token)
    if request.method not in SAFE_METHODS:
        csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
        if not csrf_header or not csrf_cookie or csrf_header != csrf_cookie or csrf_header != session.csrf_token:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive user")
    request.state.auth_session = session
    return user


def get_optional_user(
    db: Session = Depends(get_db),
    session_token: Optional[str] = Cookie(default=None, alias=settings.session_cookie_name),
) -> Optional[User]:
    if not session_token:
        return None
    try:
        session = _session_from_cookie(db, session_token)
    except HTTPException:
        return None
    return db.get(User, session.user_id)


def require_teacher(user: User = Depends(get_current_user)) -> User:
    if user.role not in {UserRole.TEACHER.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Teacher role required")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return user


def require_student(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.STUDENT.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student role required")
    return user
