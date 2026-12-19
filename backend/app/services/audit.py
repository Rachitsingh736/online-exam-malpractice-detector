"""Administrative audit rows. Summaries must not contain secrets or raw tokens."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.entities import AuditLog


def record_audit(db: Session, actor_id: str | None, action: str, target_type: str, target_id: str | None, summary: str) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action[:80],
            target_type=target_type[:40],
            target_id=target_id,
            summary=summary[:300],
        )
    )
