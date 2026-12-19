from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Response

from app.core.config import settings

password_hasher = PasswordHasher()
LABELS = ("A", "B", "C", "D")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(raw: str, hashed: str) -> bool:
    return hmac.compare_digest(hash_token(raw), hashed)


def session_expiry() -> datetime:
    return utcnow() + timedelta(hours=settings.session_ttl_hours)


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
        max_age=settings.session_ttl_hours * 3600,
    )


def set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=token,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
        max_age=settings.session_ttl_hours * 3600,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/")
    response.delete_cookie(settings.csrf_cookie_name, path="/")


def option_label(display_position: int) -> str:
    if 1 <= display_position <= 4:
        return LABELS[display_position - 1]
    raise ValueError("display_position must be 1..4")


def fingerprint_order(question_option_pairs: list[tuple[str, tuple[str, ...]]]) -> str:
    parts = []
    for question_id, option_ids in question_option_pairs:
        parts.append(f"{question_id}:" + ",".join(option_ids))
    return "|".join(parts)


class LoginLimiter:
    def __init__(self) -> None:
        self._attempts: dict[str, list[datetime]] = {}

    def too_many(self, key: str) -> bool:
        window = timedelta(seconds=settings.login_window_seconds)
        now = utcnow()
        recent = [ts for ts in self._attempts.get(key, []) if now - ts < window]
        self._attempts[key] = recent
        return len(recent) >= settings.login_max_attempts

    def record_failure(self, key: str) -> None:
        self._attempts.setdefault(key, []).append(utcnow())

    def clear(self, key: str) -> None:
        self._attempts.pop(key, None)


login_limiter = LoginLimiter()


def optional_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iso_utc(dt: Optional[datetime]) -> Optional[str]:
    aware = optional_aware(dt)
    if aware is None:
        return None
    return aware.isoformat().replace("+00:00", "Z")
