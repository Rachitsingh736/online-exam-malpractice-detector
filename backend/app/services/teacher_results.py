from __future__ import annotations

import csv
import io
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.core.security import iso_utc, optional_aware
from app.models.entities import BehaviorEvent, Exam, ExamAttempt, StudentProfile, User
from app.models.enums import AttemptStatus, EventType
from app.services.behavioral_policy import assess_attempt, serialize_assessment
from app.services.feature_engineering import extract_and_store_features
from app.services.integrity_status import compose_review_alert
from app.services.scoring import score_attempt
from app.services.tab_away import tab_away_report


def analyze_attempt(db: Session, attempt: ExamAttempt, *, force: bool = False) -> None:
    extract_and_store_features(db, attempt)
    score_attempt(db, attempt, force=force)
    assess_attempt(db, attempt)


def csv_safe(value: Any) -> Any:
    if value is None:
        return ""
    text = str(value)
    if text[:1] in {"=", "+", "-", "@"}:
        return "'" + text
    return text


def last_heartbeat(events: list[BehaviorEvent]):
    beats = [e for e in events if e.event_type == EventType.HEARTBEAT.value]
    if not beats:
        return None
    latest = max(beats, key=lambda e: optional_aware(e.client_timestamp) or optional_aware(e.server_received_at))
    return iso_utc(latest.client_timestamp)


def serialize_result_row(db: Session, student: User, attempt: ExamAttempt | None) -> dict[str, Any]:
    profile = db.get(StudentProfile, student.id)
    if attempt is None:
        alert = compose_review_alert(
            attempt_status="NOT_STARTED",
            behavioral_triggered=False,
            ml_flag=None,
            scoring_status=None,
            evidence_quality=None,
            review_status=None,
        )
        return {
            "student_id": student.id,
            "student_name": student.full_name,
            "student_email": student.email,
            "enrollment_number": profile.enrollment_number if profile else None,
            "attempt_id": None,
            "status": "NOT_STARTED",
            "obtained_marks": None,
            "total_marks": None,
            "started_at": None,
            "submitted_at": None,
            "model_score": None,
            "review_flag": None,
            "scoring_status": None,
            "review_status": None,
            "tab_away_events": None,
            "behavioral": serialize_assessment(None),
            "review_alert": alert,
        }
    behavioral = serialize_assessment(attempt.behavioral_assessment)
    ml = attempt.ml_result
    away = tab_away_report(attempt, list(attempt.events)) if attempt.events else {"tab_away_events": behavioral["metrics"].get("tab_away_events")}
    alert = compose_review_alert(
        attempt_status=attempt.status,
        behavioral_triggered=bool(behavioral["triggered"]),
        ml_flag=ml.review_flag if ml else None,
        scoring_status=ml.scoring_status if ml else None,
        evidence_quality=ml.evidence_quality if ml else None,
        review_status=attempt.review.review_status if attempt.review else None,
    )
    return {
        "student_id": student.id,
        "student_name": student.full_name,
        "student_email": student.email,
        "enrollment_number": profile.enrollment_number if profile else None,
        "attempt_id": attempt.id,
        "status": attempt.status,
        "obtained_marks": attempt.obtained_marks,
        "total_marks": attempt.total_marks,
        "started_at": iso_utc(attempt.started_at),
        "submitted_at": iso_utc(attempt.submitted_at),
        "model_score": ml.score if ml else None,
        "review_flag": ml.review_flag if ml else None,
        "scoring_status": ml.scoring_status if ml else None,
        "review_status": attempt.review.review_status if attempt.review else None,
        "tab_away_events": away.get("tab_away_events"),
        "behavioral": behavioral,
        "review_alert": alert,
        "questions_answered": sum(1 for q in attempt.questions if q.answer is not None),
        "question_count": len(attempt.questions),
        "last_heartbeat_at": last_heartbeat(list(attempt.events)),
    }


def academic_csv(rows: list[dict[str, Any]], exam: Exam) -> str:
    buf = io.StringIO()
    fields = [
        "student_name",
        "enrollment_number",
        "exam_title",
        "subject",
        "status",
        "obtained_marks",
        "total_marks",
        "percentage",
        "submitted_at",
        "results_released",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        obtained = row.get("obtained_marks")
        total = row.get("total_marks")
        pct = round(100.0 * obtained / total, 2) if obtained is not None and total else ""
        writer.writerow(
            {
                "student_name": csv_safe(row.get("student_name")),
                "enrollment_number": csv_safe(row.get("enrollment_number")),
                "exam_title": csv_safe(exam.title),
                "subject": csv_safe(exam.course.code if exam.course else ""),
                "status": csv_safe(row.get("status")),
                "obtained_marks": csv_safe(obtained),
                "total_marks": csv_safe(total),
                "percentage": csv_safe(pct),
                "submitted_at": csv_safe(row.get("submitted_at")),
                "results_released": csv_safe(exam.results_released),
            }
        )
    return buf.getvalue()


def integrity_csv(rows: list[dict[str, Any]], exam: Exam) -> str:
    buf = io.StringIO()
    fields = [
        "attempt_id",
        "student_name",
        "enrollment_number",
        "status",
        "tab_away_events",
        "alert_reasons",
        "policy_version",
        "model_score",
        "ml_flag",
        "scoring_status",
        "review_alert",
        "review_status",
        "submitted_at",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        behavioral = row.get("behavioral") or {}
        writer.writerow(
            {
                "attempt_id": csv_safe(row.get("attempt_id")),
                "student_name": csv_safe(row.get("student_name")),
                "enrollment_number": csv_safe(row.get("enrollment_number")),
                "status": csv_safe(row.get("status")),
                "tab_away_events": csv_safe(row.get("tab_away_events")),
                "alert_reasons": csv_safe("; ".join(behavioral.get("reasons") or [])),
                "policy_version": csv_safe(behavioral.get("policy_version")),
                "model_score": csv_safe(row.get("model_score")),
                "ml_flag": csv_safe(row.get("review_flag")),
                "scoring_status": csv_safe(row.get("scoring_status")),
                "review_alert": csv_safe((row.get("review_alert") or {}).get("label")),
                "review_status": csv_safe(row.get("review_status")),
                "submitted_at": csv_safe(row.get("submitted_at")),
            }
        )
    return buf.getvalue()


def load_attempts(db: Session, exam_id: str) -> list[ExamAttempt]:
    return (
        db.query(ExamAttempt)
        .options(
            joinedload(ExamAttempt.student),
            joinedload(ExamAttempt.ml_result),
            joinedload(ExamAttempt.review),
            joinedload(ExamAttempt.behavioral_assessment),
            joinedload(ExamAttempt.events),
            joinedload(ExamAttempt.questions),
        )
        .filter(ExamAttempt.exam_id == exam_id)
        .all()
    )
