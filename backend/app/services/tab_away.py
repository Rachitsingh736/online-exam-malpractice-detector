from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from app.core.security import iso_utc, optional_aware
from app.models.entities import BehaviorEvent, ExamAttempt
from app.models.enums import EventType

# Tab-away is derived only from document visibility, not window blur.
# Blur can fire for inspector, OS dialogs, or remaining on the same tab.


def _ts(event: BehaviorEvent) -> datetime:
    value = optional_aware(event.client_timestamp)
    assert value is not None
    return value


def tab_away_report(attempt: ExamAttempt, events: list[BehaviorEvent]) -> dict[str, Any]:
    started = optional_aware(attempt.started_at)
    ended = optional_aware(attempt.submitted_at) or optional_aware(attempt.deadline_at)
    ordered = sorted(events, key=lambda e: (_ts(e), e.client_seq or 0))
    intervals: list[dict[str, Any]] = []
    hidden_at: Optional[datetime] = None
    n = 0
    for event in ordered:
        if event.event_type == EventType.DOCUMENT_HIDDEN.value:
            if hidden_at is None:
                hidden_at = _ts(event)
        elif event.event_type == EventType.DOCUMENT_VISIBLE.value and hidden_at is not None:
            returned = _ts(event)
            n += 1
            duration = max((returned - hidden_at).total_seconds(), 0.0)
            intervals.append(
                {
                    "event_number": n,
                    "left_at": iso_utc(hidden_at),
                    "returned_at": iso_utc(returned),
                    "duration_seconds": round(duration, 3),
                    "quality": "COMPLETE",
                }
            )
            hidden_at = None
    incomplete = 0
    if hidden_at is not None:
        n += 1
        close_at = ended or hidden_at
        duration = max((close_at - hidden_at).total_seconds(), 0.0)
        intervals.append(
            {
                "event_number": n,
                "left_at": iso_utc(hidden_at),
                "returned_at": iso_utc(close_at) if ended else None,
                "duration_seconds": round(duration, 3) if ended else None,
                "quality": "INCOMPLETE",
            }
        )
        incomplete = 1
        hidden_at = None

    complete = [row for row in intervals if row["quality"] == "COMPLETE"]
    durations = [float(row["duration_seconds"] or 0) for row in intervals if row["duration_seconds"] is not None]
    total_away = sum(durations)
    return {
        "policy": (
            "Tab-away intervals are DOCUMENT_HIDDEN → DOCUMENT_VISIBLE pairs. "
            "WINDOW_BLUR is recorded separately and is not counted as a tab switch. "
            "An interval still open at submission is closed at submitted_at and marked INCOMPLETE. "
            "The browser cannot identify which other site or app was shown."
        ),
        "tab_away_events": len(intervals),
        "returns": len(complete),
        "incomplete_intervals": incomplete,
        "total_away_seconds": round(total_away, 3),
        "average_away_seconds": round(total_away / len(durations), 3) if durations else None,
        "longest_away_seconds": round(max(durations), 3) if durations else None,
        "first_left_at": intervals[0]["left_at"] if intervals else None,
        "last_left_at": intervals[-1]["left_at"] if intervals else None,
        "started_at": iso_utc(started),
        "ended_at": iso_utc(ended),
        "intervals": intervals,
        "unavailable": False,
    }


FEATURE_LABELS = {
    "tab_switch_per_question": "Tab-away events per question",
    "focus_loss_per_question": "Focus-loss events per question",
    "avg_active_question_time_sec": "Average active time per question (seconds)",
    "idle_time_ratio": "Inactive time proportion",
    "answer_change_per_question": "Answer revisions per question",
    "navigation_backtracks_per_question": "Backward navigation frequency",
    "question_visit_ratio": "Question coverage",
    "rapid_answer_ratio": "Rapid answering proportion",
    "copy_event_per_question": "Copy events per question",
    "paste_event_per_question": "Paste events per question",
    "completion_time_ratio": "Relative completion time",
    "tab_switch_count": "Tab-away / hidden events",
    "focus_loss_count": "Focus-loss events",
    "answer_change_count": "Answer revisions",
    "navigation_backtracks": "Backward navigations",
    "question_visit_count": "Question views (unique sequence steps)",
    "copy_event_count": "Copy-event count",
    "paste_event_count": "Paste-event count",
    "elapsed_seconds": "Attempt duration (seconds)",
    "idle_seconds": "Recorded idle time (seconds)",
    "active_seconds": "Recorded active time (seconds)",
    "tab_away_seconds": "Recorded time away from exam tab (seconds)",
}
