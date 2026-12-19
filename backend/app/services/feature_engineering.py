from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import optional_aware, utcnow
from app.models.entities import AttemptFeature, AttemptQuestion, BehaviorEvent, ExamAttempt
from app.models.enums import EventType
from app.services.tab_away import tab_away_report

FEATURE_VERSION = "v1"
ML_FEATURE_ORDER = [
    "tab_switch_per_question",
    "focus_loss_per_question",
    "avg_active_question_time_sec",
    "idle_time_ratio",
    "answer_change_per_question",
    "navigation_backtracks_per_question",
    "question_visit_ratio",
    "rapid_answer_ratio",
    "copy_event_per_question",
    "paste_event_per_question",
    "completion_time_ratio",
]


def _as_aware(dt: datetime) -> datetime:
    value = optional_aware(dt)
    assert value is not None
    return value


def compute_features(db: Session, attempt: ExamAttempt) -> dict:
    events = (
        db.query(BehaviorEvent)
        .filter(BehaviorEvent.attempt_id == attempt.id)
        .order_by(BehaviorEvent.client_seq.asc(), BehaviorEvent.server_received_at.asc())
        .all()
    )
    questions = (
        db.query(AttemptQuestion)
        .filter(AttemptQuestion.attempt_id == attempt.id)
        .order_by(AttemptQuestion.display_position.asc())
        .all()
    )
    n_questions = max(len(questions), 1)
    started = _as_aware(attempt.started_at)
    ended = _as_aware(attempt.submitted_at or utcnow())
    elapsed = max((ended - started).total_seconds(), 0.0)
    allowed = max(( _as_aware(attempt.deadline_at) - started).total_seconds(), 1.0)

    def _count(etype: str) -> int:
        n = 0
        last = None
        window = settings.event_collapse_ms / 1000.0
        for event in events:
            if event.event_type != etype:
                continue
            ts = _as_aware(event.client_timestamp)
            if last is not None and (ts - last).total_seconds() < window:
                continue
            n += 1
            last = ts
        return n

    away = tab_away_report(attempt, events)
    tab_switch_count = away["tab_away_events"]
    focus_loss_count = _count(EventType.WINDOW_BLUR.value)
    copy_event_count = _count(EventType.COPY_EVENT.value)
    paste_event_count = _count(EventType.PASTE_EVENT.value)

    answer_change_count = 0
    answered = 0
    for q in questions:
        if q.answer is not None:
            answered += 1
            answer_change_count += q.answer.changed_count

    view_seq: list[str] = []
    last_view: Optional[str] = None
    for event in events:
        if event.event_type == EventType.QUESTION_VIEW.value and event.attempt_question_id:
            if event.attempt_question_id != last_view:
                view_seq.append(event.attempt_question_id)
                last_view = event.attempt_question_id
    question_visit_count = len(view_seq)
    seen: set[str] = set()
    backtracks = 0
    for qid in view_seq:
        if qid in seen:
            backtracks += 1
        else:
            seen.add(qid)

    active_seconds: dict[str, float] = {q.id: 0.0 for q in questions}
    current_q: Optional[str] = None
    current_start: Optional[datetime] = None
    hidden = False
    idle = False

    def close_active(at: datetime) -> None:
        nonlocal current_start
        if current_q and current_start and not hidden and not idle:
            active_seconds[current_q] = active_seconds.get(current_q, 0.0) + max((at - current_start).total_seconds(), 0)
        current_start = at

    idle_seconds = 0.0
    idle_start: Optional[datetime] = None
    for event in events:
        ts = _as_aware(event.client_timestamp)
        if ts < started:
            ts = started
        if ts > ended:
            ts = ended
        if event.event_type == EventType.QUESTION_VIEW.value and event.attempt_question_id:
            close_active(ts)
            current_q = event.attempt_question_id
            current_start = ts
        elif event.event_type == EventType.QUESTION_LEAVE.value:
            close_active(ts)
            current_q = None
            current_start = None
        elif event.event_type == EventType.DOCUMENT_HIDDEN.value:
            close_active(ts)
            hidden = True
        elif event.event_type == EventType.DOCUMENT_VISIBLE.value:
            hidden = False
            current_start = ts
        elif event.event_type == EventType.IDLE_START.value:
            close_active(ts)
            idle = True
            idle_start = ts
        elif event.event_type == EventType.IDLE_END.value:
            if idle_start:
                idle_seconds += max((ts - idle_start).total_seconds(), 0)
            idle = False
            idle_start = None
            current_start = ts
    close_active(ended)
    if idle and idle_start:
        idle_seconds += max((ended - idle_start).total_seconds(), 0)

    visited = [qid for qid, secs in active_seconds.items() if secs > 0] or list(active_seconds.keys())
    avg_active = sum(active_seconds.values()) / max(len(visited), 1)
    idle_time_ratio = min(max(idle_seconds / elapsed, 0.0), 1.0) if elapsed else 0.0

    rapid = 0
    timed_answers = 0
    q_by_id = {q.id: q for q in questions}
    for qid, secs in active_seconds.items():
        q = q_by_id.get(qid)
        if q and q.answer is not None:
            timed_answers += 1
            if secs < settings.rapid_answer_seconds:
                rapid += 1
    rapid_answer_ratio = (rapid / timed_answers) if timed_answers else 0.0
    completion_time_ratio = min(max(elapsed / allowed, 0.0), 2.0)

    raw = {
        "tab_switch_count": tab_switch_count,
        "focus_loss_count": focus_loss_count,
        "avg_active_question_time_sec": round(avg_active, 3),
        "idle_time_ratio": round(idle_time_ratio, 4),
        "answer_change_count": answer_change_count,
        "navigation_backtracks": backtracks,
        "question_visit_count": question_visit_count,
        "rapid_answer_ratio": round(rapid_answer_ratio, 4),
        "copy_event_count": copy_event_count,
        "paste_event_count": paste_event_count,
        "completion_time_ratio": round(completion_time_ratio, 4),
        "n_questions": len(questions),
        "answered_questions": answered,
        "elapsed_seconds": round(elapsed, 3),
        "idle_seconds": round(idle_seconds, 3),
        "active_seconds": round(sum(active_seconds.values()), 3),
        "tab_away_seconds": away["total_away_seconds"],
        "incomplete_tab_away_intervals": away["incomplete_intervals"],
    }
    ml = {
        "tab_switch_per_question": tab_switch_count / n_questions,
        "focus_loss_per_question": focus_loss_count / n_questions,
        "avg_active_question_time_sec": avg_active,
        "idle_time_ratio": idle_time_ratio,
        "answer_change_per_question": answer_change_count / n_questions,
        "navigation_backtracks_per_question": backtracks / n_questions,
        "question_visit_ratio": question_visit_count / n_questions,
        "rapid_answer_ratio": rapid_answer_ratio,
        "copy_event_per_question": copy_event_count / n_questions,
        "paste_event_per_question": paste_event_count / n_questions,
        "completion_time_ratio": min(completion_time_ratio, 1.0),
    }
    return {"raw": raw, "ml": ml, "feature_version": FEATURE_VERSION}


def extract_and_store_features(db: Session, attempt: ExamAttempt) -> dict:
    payload = compute_features(db, attempt)
    existing = db.query(AttemptFeature).filter(AttemptFeature.attempt_id == attempt.id).one_or_none()
    blob = json.dumps(payload)
    if existing:
        existing.features_json = blob
        existing.feature_version = FEATURE_VERSION
        existing.calculated_at = utcnow()
    else:
        db.add(
            AttemptFeature(
                attempt_id=attempt.id,
                feature_version=FEATURE_VERSION,
                features_json=blob,
            )
        )
    return payload


def observed_reasons(raw: dict) -> list[dict]:
    reasons = []
    if raw.get("tab_switch_count", 0) >= 4:
        reasons.append(
            {
                "code": "visibility_changes",
                "label": "Multiple document hidden events were recorded",
                "value": raw.get("tab_switch_count"),
                "note": "Visibility changes can also come from notifications, multi-monitor setups, or accidental clicks.",
            }
        )
    if raw.get("rapid_answer_ratio", 0) >= 0.5:
        reasons.append(
            {
                "code": "rapid_answers",
                "label": "A high share of answers had very short measured dwell time",
                "value": raw.get("rapid_answer_ratio"),
                "note": "Short dwell time is not proof of outside help.",
            }
        )
    if raw.get("answer_change_count", 0) >= 6:
        reasons.append(
            {
                "code": "answer_revisions",
                "label": "Several already-saved answers were changed",
                "value": raw.get("answer_change_count"),
                "note": "Revisions can reflect careful checking rather than collusion.",
            }
        )
    if raw.get("idle_time_ratio", 0) >= 0.4:
        reasons.append(
            {
                "code": "idle_time",
                "label": "A large fraction of the attempt had no pointer/keyboard activity",
                "value": raw.get("idle_time_ratio"),
                "note": "Idle time may reflect connectivity pauses, accessibility needs, or reading off-screen notes.",
            }
        )
    if raw.get("navigation_backtracks", 0) >= 8:
        reasons.append(
            {
                "code": "rapid_navigation",
                "label": "Frequent returns to already-visited questions",
                "value": raw.get("navigation_backtracks"),
                "note": "Backtracking is also a normal review strategy.",
            }
        )
    if raw.get("copy_event_count", 0) + raw.get("paste_event_count", 0) >= 3:
        reasons.append(
            {
                "code": "copy_paste",
                "label": "Copy or paste events occurred inside the exam page",
                "value": raw.get("copy_event_count", 0) + raw.get("paste_event_count", 0),
                "note": "Clipboard contents are never stored. Paste can be legitimate.",
            }
        )
    if not reasons:
        reasons.append(
            {
                "code": "no_strong_indicator",
                "label": "No strong rule-based indicator exceeded the review heuristic",
                "value": None,
                "note": "Absence of heuristic flags does not prove honesty; presence does not prove malpractice.",
            }
        )
    return reasons
