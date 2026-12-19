"""Queue account emails without storing the token or message body."""
from __future__ import annotations

import logging
from datetime import timedelta
from html import escape

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import optional_aware, utcnow
from app.db.session import SessionLocal
from app.models.entities import ActionToken, EmailOperation, User
from app.services.email_provider import OutboundEmail, get_provider

logger = logging.getLogger(__name__)


def ensure_link_base() -> str:
    base = settings.frontend_base_url.rstrip("/")
    if settings.environment.lower() == "production":
        lowered = base.lower()
        if not lowered.startswith("https://") or "localhost" in lowered or "127.0.0.1" in lowered:
            raise HTTPException(status_code=400, detail="Set FRONTEND_BASE_URL to a public HTTPS address before sending email.")
    return base


def has_unused_activation(db: Session, user: User) -> bool:
    now = utcnow()
    rows = (
        db.query(ActionToken)
        .filter(ActionToken.user_id == user.id, ActionToken.purpose == "ACTIVATE", ActionToken.used_at.is_(None))
        .all()
    )
    for row in rows:
        expires = optional_aware(row.expires_at)
        if expires is not None and expires > now:
            return True
    return False


def resend_allowed(db: Session, user_id: str, purpose: str) -> bool:
    since = utcnow() - timedelta(seconds=settings.email_resend_window_seconds)
    count = (
        db.query(EmailOperation)
        .filter(EmailOperation.user_id == user_id, EmailOperation.purpose == purpose, EmailOperation.created_at >= since)
        .count()
    )
    return count < settings.email_resend_max


def _render(purpose: str, full_name: str, url: str) -> tuple[str, str, str]:
    if purpose == "RESET":
        subject = "Reset your examination password"
        hours = "2 hours"
        action = "Choose a new password"
    else:
        subject = "Activate your examination account"
        hours = "72 hours"
        action = "Set your password"
    plain = (
        f"Hello {full_name},\n\n"
        f"{action} for the examination platform. This link works once and expires in {hours}:\n{url}\n\n"
        "If you did not expect this message, you can ignore it. The message never contains a password."
    )
    html = (
        f"<p>Hello {escape(full_name)},</p>"
        f"<p>{action} for the examination platform. This link works once and expires in {hours}.</p>"
        f"<p><a href=\"{escape(url, quote=True)}\">{action}</a></p>"
        "<p>If you did not expect this message, you can ignore it. The message never contains a password.</p>"
    )
    return subject, plain, html


def _snapshot(op: EmailOperation, raw_path: str | None) -> dict:
    expose_link = (settings.environment in {"development", "test"} and settings.email_provider.lower() in {"development", "test"} and raw_path)
    detail = op.public_detail
    if op.status == "ACCEPTED_FOR_DELIVERY" and settings.email_provider.lower() == "azure":
        detail = "Azure accepted the message for delivery. This does not confirm it reached the inbox."
    return {
        "email_sent": op.status == "ACCEPTED_FOR_DELIVERY",
        "delivery": detail,
        "activation_path": raw_path if expose_link else None,
        "email": {
            "id": op.id,
            "status": op.status,
            "purpose": op.purpose,
            "detail": detail,
        },
    }


def _apply(op: EmailOperation, status: str, operation_id: str | None, detail: str) -> None:
    op.status = status
    op.provider_operation_id = operation_id
    op.public_detail = detail
    op.updated_at = utcnow()
    op.attempt_count = (op.attempt_count or 0) + 1


def process_email(operation_id: str, message: OutboundEmail) -> None:
    db = SessionLocal()
    try:
        op = db.get(EmailOperation, operation_id)
        if op is None or op.status in {"ACCEPTED_FOR_DELIVERY", "DELIVERED"}:
            return
        op.status = "PROCESSING"
        db.commit()
        result = get_provider().send(message)
        _apply(op, result.status, result.operation_id, result.detail)
        db.commit()
        logger.info("email operation %s status %s", op.id, op.status)
    except Exception:
        logger.info("email operation %s failed before a provider status was saved", operation_id)
        db.rollback()
        op = db.get(EmailOperation, operation_id)
        if op is not None and op.status not in {"ACCEPTED_FOR_DELIVERY", "DELIVERED"}:
            _apply(op, "FAILED", None, "The email could not be queued.")
            db.commit()
    finally:
        db.close()


def queue_account_email(
    db: Session,
    user: User,
    purpose: str,
    raw_token: str,
    background_tasks: BackgroundTasks | None = None,
) -> dict:
    path = "/reset" if purpose == "RESET" else "/activate"
    url = f"{ensure_link_base()}{path}?token={raw_token}"
    subject, plain, html = _render(purpose, user.full_name, url)
    op = EmailOperation(
        user_id=user.id,
        purpose=purpose,
        recipient=user.email,
        subject=subject,
        status="PENDING",
        provider=settings.email_provider.lower(),
        public_detail="Queued.",
    )
    db.add(op)
    db.commit()
    db.refresh(op)
    message = OutboundEmail(to=user.email, subject=subject, plain_text=plain, html=html)
    if settings.email_provider.lower() == "azure":
        if background_tasks is not None:
            background_tasks.add_task(process_email, op.id, message)
            return _snapshot(op, f"{path}?token={raw_token}")
        process_email(op.id, message)
    else:
        result = get_provider().send(message)
        _apply(op, result.status, result.operation_id, result.detail)
        db.commit()
    db.refresh(op)
    return _snapshot(op, f"{path}?token={raw_token}")


def latest_email(db: Session, user_id: str) -> dict | None:
    row = (
        db.query(EmailOperation)
        .filter(EmailOperation.user_id == user_id)
        .order_by(EmailOperation.created_at.desc())
        .first()
    )
    if row is None:
        return None
    return {"id": row.id, "purpose": row.purpose, "status": row.status, "detail": row.public_detail}
