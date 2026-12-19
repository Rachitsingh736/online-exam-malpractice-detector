from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from app.core.config import settings
from app.core.security import optional_aware
from app.models.entities import AttemptQuestion, BehaviorEvent
from app.models.enums import EventType


def _ts(event: BehaviorEvent) -> datetime:
    value = optional_aware(event.client_timestamp)
    assert value is not None
    return value


def question_activity(
    questions: list[AttemptQuestion],
    events: list[BehaviorEvent],
    started: datetime,
    ended: datetime,
) -> list[dict[str, Any]]:
    q_by_id = {q.id: q for q in questions}
    views: dict[str, int] = {q.id: 0 for q in questions}
    active: dict[str, float] = {q.id: 0.0 for q in questions}
    current: Optional[str] = None
    current_start: Optional[datetime] = None
    hidden = False
    idle = False

    def close(at: datetime) -> None:
        nonlocal current_start
        if current and current_start and not hidden and not idle:
            active[current] = active.get(current, 0.0) + max((at - current_start).total_seconds(), 0)
        current_start = at

    for event in sorted(events, key=lambda e: (_ts(e), e.client_seq or 0)):
        ts = _ts(event)
        if ts < started:
            ts = started
        if ts > ended:
            ts = ended
        if event.event_type == EventType.QUESTION_VIEW.value and event.attempt_question_id:
            close(ts)
            qid = event.attempt_question_id
            if qid in views:
                views[qid] += 1
            current = qid
            current_start = ts
            last_view = qid
        elif event.event_type == EventType.QUESTION_LEAVE.value:
            close(ts)
            current = None
            current_start = None
        elif event.event_type == EventType.DOCUMENT_HIDDEN.value:
            close(ts)
            hidden = True
        elif event.event_type == EventType.DOCUMENT_VISIBLE.value:
            hidden = False
            current_start = ts
        elif event.event_type == EventType.IDLE_START.value:
            close(ts)
            idle = True
        elif event.event_type == EventType.IDLE_END.value:
            idle = False
            current_start = ts
    close(ended)

    rows = []
    for q in sorted(questions, key=lambda x: x.display_position):
        view_count = views.get(q.id, 0)
        secs = round(active.get(q.id, 0.0), 3)
        answered = q.answer is not None
        rapid = answered and 0 < secs < settings.rapid_answer_seconds
        rows.append(
            {
                "display_number": q.display_position,
                "attempt_question_id": q.id,
                "exam_question_id": q.exam_question_id,
                "view_count": view_count,
                "revisit_count": max(view_count - 1, 0),
                "answered": answered,
                "answer_revision_count": q.answer.changed_count if q.answer is not None else 0,
                "time_viewed_seconds": secs,
                "marked_for_review": bool(q.marked_for_review),
                "rapidly_answered": rapid,
            }
        )
    return rows
