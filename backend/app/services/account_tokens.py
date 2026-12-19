from __future__ import annotations

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import hash_password, hash_token, new_token, optional_aware, utcnow
from app.models.entities import ActionToken, AuthSession, User


def password_is_strong(password: str) -> bool:
    return len(password) >= 8 and any(ch.isalpha() for ch in password) and any(ch.isdigit() for ch in password)


def invalidate_unused(db: Session, user: User, purpose: str) -> None:
    now = utcnow()
    rows = (
        db.query(ActionToken)
        .filter(ActionToken.user_id == user.id, ActionToken.purpose == purpose, ActionToken.used_at.is_(None))
        .all()
    )
    for row in rows:
        row.used_at = now


def issue_token(db: Session, user: User, purpose: str, hours: int = 24, replace_existing: bool = False) -> str:
    if replace_existing:
        invalidate_unused(db, user, purpose)
    raw = new_token(32)
    db.add(
        ActionToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(hours=hours),
        )
    )
    db.flush()
    return raw


def consume_token(db: Session, raw: str, purpose: str, new_password: str) -> User:
    row = db.query(ActionToken).filter(ActionToken.token_hash == hash_token(raw), ActionToken.purpose == purpose).one_or_none()
    if row is None or row.used_at is not None:
        raise HTTPException(status_code=400, detail="This link is invalid or already used")
    expires = optional_aware(row.expires_at)
    if expires is None or expires < utcnow():
        raise HTTPException(status_code=400, detail="This link has expired")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Account not found")
    if not password_is_strong(new_password):
        raise HTTPException(status_code=400, detail="Use at least 8 characters with a letter and a number")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.is_active = True
    row.used_at = utcnow()
    now = utcnow()
    for session in db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)).all():
        session.revoked_at = now
    db.commit()
    return user
