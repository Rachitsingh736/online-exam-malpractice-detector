from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import optional_aware, utcnow
from app.models.entities import BehaviorEvent, ExamAttempt
from app.models.enums import AttemptStatus, EventType

ALLOWED_META_KEYS = {"visibility", "online", "reason", "source"}


def ingest_events(db: Session, attempt: ExamAttempt, events: list[Any], *, answers_closed: bool = False) -> dict:
    grace = False
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        submitted = optional_aware(attempt.submitted_at)
        grace = submitted is not None and (utcnow() - submitted).total_seconds() <= 45
        if not grace:
            raise HTTPException(status_code=409, detail="Attempt is closed")
    if len(events) > settings.event_batch_max:
        raise HTTPException(status_code=400, detail="Event batch too large")

    question_refs = {q.public_ref: q.id for q in attempt.questions}
    existing = {
        row[0]
        for row in db.query(BehaviorEvent.client_event_id).filter(BehaviorEvent.attempt_id == attempt.id).all()
    }
    accepted = 0
    duplicates = 0
    rejected = 0
    for event in events:
        try:
            event_type = EventType(event.event_type)
        except ValueError:
            rejected += 1
            continue
        if event.client_event_id in existing:
            duplicates += 1
            continue
        question_id = None
        if event.attempt_question_ref:
            question_id = question_refs.get(event.attempt_question_ref)
            if question_id is None:
                rejected += 1
                continue
        meta: dict[str, Any] = {}
        if event.metadata:
            for key, value in event.metadata.items():
                if key in ALLOWED_META_KEYS and isinstance(value, (str, int, bool, float)):
                    meta[key] = value
        ts = optional_aware(event.client_timestamp) or utcnow()
        started = optional_aware(attempt.started_at) or utcnow()
        if ts < started:
            ts = started
        if ts > utcnow():
            ts = utcnow()
        db.add(
            BehaviorEvent(
                attempt_id=attempt.id,
                client_event_id=event.client_event_id,
                event_type=event_type.value,
                attempt_question_id=question_id,
                client_seq=event.client_seq,
                client_timestamp=ts,
                server_received_at=utcnow(),
                sanitized_metadata_json=json.dumps(meta) if meta else None,
            )
        )
        existing.add(event.client_event_id)
        accepted += 1
    db.commit()
    if grace and accepted:
        from app.services.teacher_results import analyze_attempt

        analyze_attempt(db, attempt, force=True)
        db.commit()
    return {"accepted": accepted, "duplicates": duplicates, "rejected": rejected, "telemetry_grace": grace}
