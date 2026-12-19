from __future__ import annotations

import csv
import io
import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.core.dependencies import require_teacher
from app.core.security import iso_utc, optional_aware, utcnow
from app.db.session import get_db
from app.models.entities import (
    AttemptQuestion,
    Course,
    Exam,
    ExamQuestion,
    ExamAttempt,
    ManualReview,
    MlAttemptResult,
    QuestionBankQuestion,
    ReviewHistory,
    StudentCourseEnrollment,
    StudentProfile,
    User,
)
from app.models.enums import AttemptStatus, EnrollmentStatus, ReviewStatus, UserRole
from app.services.access import can_manage_exam, teacher_course_ids
from app.schemas.teacher import (
    AssignStudentsIn,
    ExamCreate,
    ExamQuestionAdd,
    ExamUpdate,
    QuestionCreate,
    QuestionUpdate,
    ReviewIn,
)
from app.services import exam_service
from app.services.attempt_service import maybe_expire

router = APIRouter(prefix="/teacher", tags=["teacher"])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.academics import teacher_offering_ids

    course_ids = teacher_course_ids(db, teacher)
    assigned = teacher_offering_ids(db, teacher)
    query = db.query(Exam)
    if teacher.role != UserRole.ADMIN.value and assigned:
        query = query.filter(Exam.offering_id.in_(assigned))
    elif course_ids:
        query = query.filter((Exam.teacher_id == teacher.id) | (Exam.course_id.in_(course_ids)))
    else:
        query = query.filter(Exam.teacher_id == teacher.id)
    exams = query.all()
    exam_ids = [e.id for e in exams]
    attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id.in_(exam_ids)).all() if exam_ids else []
    for attempt in attempts:
        maybe_expire(db, attempt)
    if teacher.role != UserRole.ADMIN.value and assigned:
        students = (
            db.query(StudentCourseEnrollment.student_id)
            .filter(StudentCourseEnrollment.offering_id.in_(assigned), StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
            .distinct()
            .count()
        )
    elif course_ids:
        students = (
            db.query(StudentCourseEnrollment.student_id)
            .filter(StudentCourseEnrollment.course_id.in_(course_ids), StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
            .distinct()
            .count()
        )
    else:
        students = 0
    flagged = (
        db.query(MlAttemptResult)
        .join(ExamAttempt, ExamAttempt.id == MlAttemptResult.attempt_id)
        .filter(ExamAttempt.exam_id.in_(exam_ids), MlAttemptResult.review_flag.is_(True))
        .count()
        if exam_ids
        else 0
    )
    pending_reviews = (
        db.query(ManualReview)
        .join(ExamAttempt, ExamAttempt.id == ManualReview.attempt_id)
        .filter(ExamAttempt.exam_id.in_(exam_ids), ManualReview.review_status == ReviewStatus.PENDING.value)
        .count()
        if exam_ids
        else 0
    )
    completed = [a for a in attempts if a.status != AttemptStatus.IN_PROGRESS.value]
    recent = sorted(exams, key=lambda e: e.created_at, reverse=True)[:6]
    return {
        "total_exams": len(exams),
        "published_exams": sum(1 for e in exams if e.status == "PUBLISHED"),
        "assigned_students": students,
        "course_count": len(course_ids),
        "completed_attempts": len(completed),
        "flagged_attempts": flagged,
        "pending_reviews": pending_reviews,
        "in_progress_attempts": sum(1 for a in attempts if a.status == AttemptStatus.IN_PROGRESS.value),
        "upcoming_exams": sum(1 for exam in exams if exam.status == "PUBLISHED" and optional_aware(exam.availability_start_at) and optional_aware(exam.availability_start_at) > utcnow()),
        "released_results": sum(1 for exam in exams if exam.results_released),
        "recent_exams": [
            {
                "id": e.id,
                "title": e.title,
                "status": e.status,
                "question_count": len(e.questions),
                "created_at": e.created_at,
            }
            for e in recent
        ],
    }




@router.get("/questions")
def questions(
    q: Optional[str] = None,
    topic: Optional[str] = None,
    include_archived: bool = False,
    course_id: Optional[str] = None,
    for_exam: bool = Query(False),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    items = exam_service.list_questions(db, teacher, q, topic, include_archived, course_id=course_id, for_exam=for_exam)
    return [exam_service.serialize_question(item, teacher=teacher, db=db) for item in items]


@router.post("/questions")
def create_question(payload: QuestionCreate, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    question = exam_service.create_question(db, teacher, payload)
    question = exam_service.get_teacher_question(db, teacher, question.id)
    return exam_service.serialize_question(question, teacher=teacher, db=db)


@router.post("/questions/import/pdf/preview")
async def preview_pdf_questions(
    course_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    from app.services.access import require_course_access
    from app.services.pdf_questions import extract_pdf_text, parse_question_text

    require_course_access(db, teacher, course_id)
    content = await file.read()
    questions = parse_question_text(extract_pdf_text(content))
    return {"course_id": course_id, "count": len(questions), "questions": questions}


class PdfConfirmIn(BaseModel):
    course_id: str
    questions: list[dict]


@router.post("/questions/import/pdf/confirm")
def confirm_pdf_questions(payload: PdfConfirmIn, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.schemas.teacher import OptionIn, QuestionCreate
    from app.services.access import require_course_access
    from app.services.exam_service import create_question

    require_course_access(db, teacher, payload.course_id)
    created = 0
    skipped = 0
    rejected = 0
    for item in payload.questions:
        options = item.get("options") or []
        answer = (item.get("answer") or "").upper()
        if item.get("warnings") or not item.get("text") or len(options) < 2 or not answer:
            rejected += 1
            continue
        existing = (
            db.query(QuestionBankQuestion)
            .filter(
                QuestionBankQuestion.teacher_id == teacher.id,
                QuestionBankQuestion.course_id == payload.course_id,
                QuestionBankQuestion.text == item["text"].strip(),
                QuestionBankQuestion.archived_at.is_(None),
            )
            .one_or_none()
        )
        if existing is not None:
            skipped += 1
            continue
        mapped = []
        for option in options:
            letter = str(option.get("letter") or "").upper()
            text = str(option.get("text") or "").strip()
            if letter not in {"A", "B", "C", "D"} or not text:
                mapped = []
                break
            mapped.append(OptionIn(text=text, is_correct=letter == answer))
        if len(mapped) != 4 or sum(1 for option in mapped if option.is_correct) != 1:
            rejected += 1
            continue
        create_question(
            db,
            teacher,
            QuestionCreate(
                text=item["text"].strip(),
                topic=item.get("topic"),
                difficulty=item.get("difficulty"),
                marks=int(item.get("marks") or 1),
                course_id=payload.course_id,
                options=mapped,
            ),
        )
        created += 1
    return {"created": created, "skipped": skipped, "rejected": rejected}


@router.get("/questions/import/csv/template")
def question_csv_template(_: User = Depends(require_teacher)):
    from app.services.csv_questions import TEMPLATE

    return Response(TEMPLATE, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=question-template.csv"})


@router.post("/questions/import/csv/preview")
async def preview_csv_questions(
    course_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    from app.services.access import require_course_access
    from app.services.csv_questions import parse_question_csv

    require_course_access(db, teacher, course_id)
    questions = parse_question_csv(await file.read())
    return {"course_id": course_id, "count": len(questions), "questions": questions}


@router.get("/questions/{question_id}")
def get_question(question_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return exam_service.serialize_question(exam_service.get_teacher_question(db, teacher, question_id), teacher=teacher, db=db)


@router.put("/questions/{question_id}")
def update_question(
    question_id: str, payload: QuestionUpdate, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)
):
    question = exam_service.update_question(db, teacher, question_id, payload)
    return exam_service.serialize_question(question, teacher=teacher, db=db)


@router.delete("/questions/{question_id}")
def archive_question(question_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    exam_service.archive_question(db, teacher, question_id)
    return {"ok": True}


@router.get("/exams")
def list_exams(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.academics import teacher_offering_ids

    course_ids = teacher_course_ids(db, teacher)
    assigned = teacher_offering_ids(db, teacher)
    query = db.query(Exam).options(
        joinedload(Exam.questions),
        joinedload(Exam.assignments),
        joinedload(Exam.course),
        joinedload(Exam.teacher),
        joinedload(Exam.offering),
    )
    if teacher.role != UserRole.ADMIN.value and assigned:
        query = query.filter(Exam.offering_id.in_(assigned))
    elif course_ids:
        query = query.filter((Exam.teacher_id == teacher.id) | (Exam.course_id.in_(course_ids)))
    else:
        query = query.filter(Exam.teacher_id == teacher.id)
    exams = query.order_by(Exam.created_at.desc()).all()
    return [exam_service.serialize_exam(exam) for exam in exams]


@router.post("/exams")
def create_exam(payload: ExamCreate, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    exam = exam_service.create_exam(db, teacher, payload)
    return exam_service.serialize_exam(exam_service.get_teacher_exam(db, teacher, exam.id))


@router.get("/exams/{exam_id}")
def get_exam(exam_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return exam_service.serialize_exam(exam_service.get_teacher_exam(db, teacher, exam_id))


@router.put("/exams/{exam_id}")
def update_exam(exam_id: str, payload: ExamUpdate, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    exam = exam_service.update_exam(db, teacher, exam_id, payload)
    return exam_service.serialize_exam(exam)


@router.post("/exams/{exam_id}/questions")
def add_questions(
    exam_id: str, payload: ExamQuestionAdd, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)
):
    exam = exam_service.add_questions_to_exam(db, teacher, exam_id, payload.question_ids)
    return exam_service.serialize_exam(exam)


@router.delete("/exams/{exam_id}/questions/{exam_question_id}")
def remove_question(
    exam_id: str, exam_question_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)
):
    exam_service.remove_exam_question(db, teacher, exam_id, exam_question_id)
    return {"ok": True}


@router.post("/exams/{exam_id}/assign")
def assign(exam_id: str, payload: AssignStudentsIn, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    exam = exam_service.assign_students(
        db, teacher, exam_id, payload.student_ids, assignment_policy=payload.assignment_policy
    )
    return exam_service.serialize_exam(exam)


@router.post("/exams/{exam_id}/publish")
def publish(exam_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return exam_service.serialize_exam(exam_service.publish_exam(db, teacher, exam_id))


@router.post("/exams/{exam_id}/close")
def close(exam_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return exam_service.serialize_exam(exam_service.close_exam(db, teacher, exam_id))


@router.post("/exams/{exam_id}/release-results")
def release(exam_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return exam_service.serialize_exam(exam_service.release_results(db, teacher, exam_id))


@router.get("/exams/{exam_id}/results")
def results(
    exam_id: str,
    export: bool = Query(default=False),
    export_kind: str = Query(default="academic"),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    from app.services.teacher_results import academic_csv, analyze_attempt, integrity_csv, load_attempts, serialize_result_row

    exam = exam_service.get_teacher_exam(db, teacher, exam_id)
    attempts = load_attempts(db, exam.id)
    dirty = False
    for attempt in attempts:
        maybe_expire(db, attempt)
        if attempt.status != AttemptStatus.IN_PROGRESS.value and attempt.behavioral_assessment is None:
            analyze_attempt(db, attempt)
            dirty = True
    if dirty:
        db.commit()
        attempts = load_attempts(db, exam.id)
    roster = exam_service.result_students_for_exam(db, exam)
    rows = []
    for student in roster:
        attempt = next((a for a in attempts if a.student_id == student.id), None)
        rows.append(serialize_result_row(db, student, attempt))
    submitted = [r for r in rows if r["status"] in {AttemptStatus.SUBMITTED.value, AttemptStatus.EXPIRED.value}]
    summary = {
        "assigned": len(rows),
        "submitted": len(submitted),
        "in_progress": sum(1 for r in rows if r["status"] == AttemptStatus.IN_PROGRESS.value),
        "not_started": sum(1 for r in rows if r["status"] == "NOT_STARTED"),
        "average_marks": (
            round(sum(r["obtained_marks"] or 0 for r in submitted) / len(submitted), 2) if submitted else None
        ),
        "behavioral_review": sum(1 for r in rows if r["review_alert"]["code"] in {"BEHAVIORAL_REVIEW_REQUIRED", "MULTIPLE_REVIEW_SIGNALS"}),
        "ml_review": sum(1 for r in rows if r["review_alert"]["ml_review_required"]),
        "manual_pending": sum(1 for r in rows if r["status"] != "NOT_STARTED" and (r["review_status"] in {None, "PENDING"})),
    }
    if export:
        body = integrity_csv(rows, exam) if export_kind == "integrity" else academic_csv(rows, exam)
        filename = f"exam-{exam.id}-{'integrity' if export_kind == 'integrity' else 'academic'}.csv"
        return StreamingResponse(
            iter([body]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    return {"exam": exam_service.serialize_exam(exam), "attempts": rows, "summary": summary}


@router.get("/exams/{exam_id}/monitor")
def monitor_exam(exam_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.core.security import utcnow
    from app.services.teacher_results import load_attempts, serialize_result_row

    exam = exam_service.get_teacher_exam(db, teacher, exam_id)
    attempts = load_attempts(db, exam.id)
    roster = exam_service.result_students_for_exam(db, exam)
    rows = []
    for student in roster:
        attempt = next((a for a in attempts if a.student_id == student.id), None)
        if attempt:
            maybe_expire(db, attempt)
        row = serialize_result_row(db, student, attempt)
        last = row.get("last_heartbeat_at")
        stale = True
        if last:
            from datetime import datetime, timezone

            try:
                parsed = datetime.fromisoformat(last.replace("Z", "+00:00"))
                stale = (utcnow() - parsed).total_seconds() > 45
            except ValueError:
                stale = True
        row["connection"] = "stale" if stale else "recent"
        if row["status"] != AttemptStatus.IN_PROGRESS.value:
            row["connection"] = "offline"
        rows.append(row)
    return {"exam": exam_service.serialize_exam(exam), "generated_at": iso_utc(utcnow()), "students": rows}


@router.get("/integrity-policy")
def get_integrity_policy(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.behavioral_policy import default_policy_document, ensure_institution_policy

    row = ensure_institution_policy(db)
    db.commit()
    return json.loads(row.rules_json)


@router.put("/integrity-policy")
def put_integrity_policy(payload: dict, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.audit import record_audit
    from app.services.behavioral_policy import DEMO_RULES, POLICY_VERSION, default_policy_document, ensure_institution_policy
    from app.models.entities import IntegrityPolicy

    if teacher.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=403, detail="Only administrators may change the institution review policy")
    current = ensure_institution_policy(db)
    current.is_active = False
    doc = default_policy_document()
    if isinstance(payload.get("rules"), list):
        allowed = {rule["id"]: rule for rule in DEMO_RULES}
        merged = []
        for rule in payload["rules"]:
            base = dict(allowed.get(rule.get("id") or "", {}))
            if not base:
                continue
            if "enabled" in rule:
                base["enabled"] = bool(rule["enabled"])
            if "threshold" in rule:
                try:
                    base["threshold"] = float(rule["threshold"])
                except (TypeError, ValueError):
                    pass
            merged.append(base)
        if merged:
            doc["rules"] = merged
    doc["version"] = f"{POLICY_VERSION}-{iso_utc(utcnow())[:19]}"
    row = IntegrityPolicy(name=doc["name"], version=doc["version"], rules_json=json.dumps(doc), is_active=True, created_by_id=teacher.id)
    db.add(row)
    record_audit(db, teacher.id, "integrity_policy_updated", "integrity_policy", row.id, doc["version"])
    db.commit()
    return doc


@router.get("/attempts/{attempt_id}")
def attempt_detail(attempt_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    attempt = (
        db.query(ExamAttempt)
        .options(
            joinedload(ExamAttempt.exam).joinedload(Exam.course),
            joinedload(ExamAttempt.exam).joinedload(Exam.teacher),
            joinedload(ExamAttempt.student),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.answer),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.options),
            joinedload(ExamAttempt.features),
            joinedload(ExamAttempt.ml_result).joinedload(MlAttemptResult.model_version),
            joinedload(ExamAttempt.review),
            joinedload(ExamAttempt.events),
            joinedload(ExamAttempt.behavioral_assessment),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.exam_question).joinedload(ExamQuestion.options),
        )
        .filter(ExamAttempt.id == attempt_id)
        .one_or_none()
    )
    if attempt is None or not can_manage_exam(db, teacher, attempt.exam):
        raise HTTPException(status_code=404, detail="Attempt not found")
    maybe_expire(db, attempt)
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        from app.services.teacher_results import analyze_attempt

        analyze_attempt(db, attempt)
        db.commit()
        db.refresh(attempt)
    features = json.loads(attempt.features.features_json) if attempt.features else None
    reasons = json.loads(attempt.ml_result.observed_reasons_json) if attempt.ml_result and attempt.ml_result.observed_reasons_json else []
    evidence = json.loads(attempt.ml_result.evidence_json) if attempt.ml_result and attempt.ml_result.evidence_json else None
    explanation = json.loads(attempt.ml_result.explanation_json) if attempt.ml_result and attempt.ml_result.explanation_json else None
    event_counts: dict[str, int] = {}
    timeline = []
    synthetic = 0
    for event in sorted(attempt.events, key=lambda e: (e.client_seq, e.server_received_at)):
        event_counts[event.event_type] = event_counts.get(event.event_type, 0) + 1
        meta = json.loads(event.sanitized_metadata_json) if event.sanitized_metadata_json else {}
        if meta.get("source") == "demo_synthetic":
            synthetic += 1
        timeline.append(
            {
                "event_type": event.event_type,
                "client_seq": event.client_seq,
                "client_timestamp": iso_utc(event.client_timestamp),
                "server_received_at": iso_utc(event.server_received_at),
                "attempt_question_id": event.attempt_question_id,
                "source": meta.get("source") or "browser",
            }
        )
    profile = db.get(StudentProfile, attempt.student_id)
    from app.core.security import optional_aware, utcnow
    from app.services.behavioral_policy import serialize_assessment
    from app.services.integrity_status import compose_review_alert
    from app.services.question_activity import question_activity
    from app.services.tab_away import FEATURE_LABELS, tab_away_report

    started = optional_aware(attempt.started_at) or utcnow()
    ended = optional_aware(attempt.submitted_at) or utcnow()
    away = tab_away_report(attempt, list(attempt.events))
    activity = question_activity(list(attempt.questions), list(attempt.events), started, ended)
    q_by_id = {q.id: q for q in attempt.questions}
    for row in activity:
        aq = q_by_id.get(row["attempt_question_id"])
        eq = aq.exam_question if aq else None
        chosen = None
        correct = None
        if eq:
            correct_opt = next((o for o in eq.options if o.is_correct), None)
            correct = correct_opt.frozen_text if correct_opt else None
            row["question_text"] = eq.frozen_text
            row["topic"] = eq.topic
            row["marks"] = eq.frozen_marks
        if aq and aq.answer:
            chosen_opt = next((o for o in eq.options if o.id == aq.answer.chosen_exam_question_option_id), None) if eq else None
            chosen = chosen_opt.frozen_text if chosen_opt else None
            row["awarded_marks"] = eq.frozen_marks if chosen_opt and chosen_opt.is_correct else 0
        else:
            row["awarded_marks"] = 0
        row["selected_answer"] = chosen
        row["correct_answer"] = correct
        row["correct"] = bool(chosen and correct and chosen == correct)
    threshold = None
    if attempt.ml_result:
        threshold = attempt.ml_result.threshold_used
        if threshold is None and attempt.ml_result.model_version:
            threshold = attempt.ml_result.model_version.threshold
    score = attempt.ml_result.score if attempt.ml_result else None
    threshold_display = round(float(threshold) * 100.0, 2) if threshold is not None and float(threshold) <= 1 else threshold
    history = (
        db.query(ReviewHistory)
        .options(joinedload(ReviewHistory.teacher))
        .filter(ReviewHistory.attempt_id == attempt.id)
        .order_by(ReviewHistory.changed_at.desc())
        .all()
    )
    return {
        "disclaimer": "Unusual behavior is not proof of malpractice. Manual review required. Model scores describe similarity to simulated_suspicious labels only.",
        "telemetry_origin": "demo_synthetic" if synthetic else "browser",
        "synthetic_event_count": synthetic,
        "attempt_id": attempt.id,
        "attempt_ref": attempt.public_ref,
        "status": attempt.status,
        "student": {
            "id": attempt.student.id,
            "full_name": attempt.student.full_name,
            "email": attempt.student.email,
            "enrollment_number": profile.enrollment_number if profile else None,
        },
        "exam": {
            "id": attempt.exam.id,
            "title": attempt.exam.title,
            "course_code": attempt.exam.course.code if attempt.exam.course else None,
            "course_title": attempt.exam.course.title if attempt.exam.course else None,
            "teacher_name": attempt.exam.teacher.full_name if attempt.exam.teacher else None,
        },
        "started_at": iso_utc(attempt.started_at),
        "deadline_at": iso_utc(attempt.deadline_at),
        "submitted_at": iso_utc(attempt.submitted_at),
        "duration_seconds": round((ended - started).total_seconds(), 3),
        "obtained_marks": attempt.obtained_marks,
        "total_marks": attempt.total_marks,
        "presentation": {
            "questions": [
                {
                    "display_position": q.display_position,
                    "exam_question_id": q.exam_question_id,
                    "marked_for_review": bool(q.marked_for_review),
                    "answered": q.answer is not None,
                    "option_positions": [
                        {"display_position": o.display_position, "exam_question_option_id": o.exam_question_option_id}
                        for o in sorted(q.options, key=lambda x: x.display_position)
                    ],
                }
                for q in sorted(attempt.questions, key=lambda x: x.display_position)
            ]
        },
        "event_counts": event_counts,
        "timeline": timeline,
        "tab_away": away,
        "question_activity": activity,
        "feature_labels": FEATURE_LABELS,
        "features": features,
        "ml": {
            "score": score,
            "score_scale": "0-100 similarity to simulated_suspicious labels",
            "review_flag": attempt.ml_result.review_flag if attempt.ml_result else None,
            "model_version_label": (
                attempt.ml_result.model_version_label
                if attempt.ml_result and attempt.ml_result.model_version_label
                else ("Legacy model — version unavailable" if attempt.ml_result and attempt.ml_result.score is not None else None)
            ),
            "scoring_status": attempt.ml_result.scoring_status if attempt.ml_result else "NOT_TRAINED",
            "evidence_quality": attempt.ml_result.evidence_quality if attempt.ml_result else None,
            "evidence": evidence,
            "inference_proba": attempt.ml_result.inference_proba if attempt.ml_result else None,
            "classifier_name": attempt.ml_result.classifier_name if attempt.ml_result else None,
            "threshold": threshold,
            "threshold_display": threshold_display,
            "label_meaning": "Experimental similarity to simulated_suspicious training labels, not P(cheated).",
            "reasons": reasons,
            "explanation": explanation,
            "model_version_id": attempt.ml_result.model_version_id if attempt.ml_result else None,
            "scored_at": iso_utc(attempt.ml_result.scored_at) if attempt.ml_result else None,
            "data_origin": attempt.ml_result.model_version.data_origin if attempt.ml_result and attempt.ml_result.model_version else None,
        },
        "behavioral": serialize_assessment(attempt.behavioral_assessment),
        "review_alert": compose_review_alert(
            attempt_status=attempt.status,
            behavioral_triggered=bool(serialize_assessment(attempt.behavioral_assessment)["triggered"]),
            ml_flag=attempt.ml_result.review_flag if attempt.ml_result else None,
            scoring_status=attempt.ml_result.scoring_status if attempt.ml_result else None,
            evidence_quality=attempt.ml_result.evidence_quality if attempt.ml_result else None,
            review_status=attempt.review.review_status if attempt.review else None,
        ),
        "review": {
            "status": attempt.review.review_status if attempt.review else ReviewStatus.PENDING.value,
            "notes": attempt.review.teacher_notes if attempt.review else None,
            "reviewed_at": attempt.review.reviewed_at if attempt.review else None,
            "teacher_id": attempt.review.teacher_id if attempt.review else None,
            "history": [
                {
                    "previous_status": h.previous_status,
                    "new_status": h.new_status,
                    "notes": h.notes,
                    "changed_at": h.changed_at,
                    "teacher_name": h.teacher.full_name if h.teacher else None,
                }
                for h in history
            ],
        },
    }


@router.post("/attempts/{attempt_id}/review")
def review_attempt(
    attempt_id: str, payload: ReviewIn, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)
):
    if payload.review_status not in {s.value for s in ReviewStatus}:
        raise HTTPException(status_code=400, detail="Invalid review status")
    attempt = db.query(ExamAttempt).options(joinedload(ExamAttempt.exam), joinedload(ExamAttempt.review)).filter(ExamAttempt.id == attempt_id).one_or_none()
    if attempt is None or not can_manage_exam(db, teacher, attempt.exam):
        raise HTTPException(status_code=404, detail="Attempt not found")
    from app.core.security import utcnow

    previous = attempt.review.review_status if attempt.review else None
    if attempt.review is None:
        attempt.review = ManualReview(
            attempt_id=attempt.id,
            teacher_id=teacher.id,
            review_status=payload.review_status,
            teacher_notes=payload.teacher_notes,
            reviewed_at=utcnow(),
        )
        db.add(attempt.review)
        db.flush()
    else:
        attempt.review.review_status = payload.review_status
        attempt.review.teacher_notes = payload.teacher_notes
        attempt.review.reviewed_at = utcnow()
        attempt.review.teacher_id = teacher.id
    db.add(
        ReviewHistory(
            attempt_id=attempt.id,
            review_id=attempt.review.id,
            teacher_id=teacher.id,
            previous_status=previous,
            new_status=payload.review_status,
            notes=payload.teacher_notes,
        )
    )
    db.commit()
    return {"ok": True, "review_status": payload.review_status}


@router.get("/integrity-reviews")
def integrity_reviews(
    course_id: Optional[str] = None,
    exam_id: Optional[str] = None,
    review_status: Optional[str] = None,
    flagged: Optional[bool] = None,
    evidence_quality: Optional[str] = None,
    q: Optional[str] = None,
    submitted_from: Optional[str] = None,
    submitted_to: Optional[str] = None,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    course_ids = teacher_course_ids(db, teacher)
    query = (
        db.query(ExamAttempt)
        .options(
            joinedload(ExamAttempt.student).joinedload(User.profile),
            joinedload(ExamAttempt.exam).joinedload(Exam.course),
            joinedload(ExamAttempt.exam).joinedload(Exam.teacher),
            joinedload(ExamAttempt.ml_result),
            joinedload(ExamAttempt.review),
            joinedload(ExamAttempt.behavioral_assessment),
        )
        .join(Exam, Exam.id == ExamAttempt.exam_id)
    )
    if course_ids:
        query = query.filter((Exam.teacher_id == teacher.id) | (Exam.course_id.in_(course_ids)))
    else:
        query = query.filter(Exam.teacher_id == teacher.id)
    query = query.filter(ExamAttempt.status != AttemptStatus.IN_PROGRESS.value)
    if course_id:
        if course_ids and course_id not in course_ids:
            raise HTTPException(status_code=403, detail="Not authorized for this course")
        query = query.filter(Exam.course_id == course_id)
    if exam_id:
        query = query.filter(ExamAttempt.exam_id == exam_id)
    rows = query.order_by(ExamAttempt.submitted_at.desc()).all()
    out = []
    dirty = False
    for attempt in rows:
        if attempt.ml_result is None or attempt.ml_result.evidence_quality is None or attempt.behavioral_assessment is None:
            from app.services.teacher_results import analyze_attempt

            analyze_attempt(db, attempt)
            dirty = True
        ml = attempt.ml_result
        if flagged is True and not (ml and ml.review_flag):
            continue
        if flagged is False and ml and ml.review_flag:
            continue
        if evidence_quality and (not ml or ml.evidence_quality != evidence_quality):
            continue
        status = attempt.review.review_status if attempt.review else ReviewStatus.PENDING.value
        if review_status and status != review_status:
            continue
        profile = attempt.student.profile
        if q:
            needle = q.lower()
            hay = " ".join(
                filter(
                    None,
                    [
                        attempt.student.full_name,
                        attempt.student.email,
                        profile.enrollment_number if profile else None,
                        attempt.exam.title,
                        attempt.exam.course.code if attempt.exam.course else None,
                    ],
                )
            ).lower()
            if needle not in hay:
                continue
        stamp = iso_utc(attempt.submitted_at) or ""
        start_bound = f"{submitted_from}T00:00:00Z" if submitted_from and len(submitted_from) == 10 else submitted_from
        end_bound = f"{submitted_to}T23:59:59Z" if submitted_to and len(submitted_to) == 10 else submitted_to
        if start_bound and stamp < start_bound:
            continue
        if end_bound and stamp > end_bound:
            continue
        from app.services.behavioral_policy import serialize_assessment
        from app.services.integrity_status import compose_review_alert

        behavioral = serialize_assessment(attempt.behavioral_assessment)
        alert = compose_review_alert(
            attempt_status=attempt.status,
            behavioral_triggered=bool(behavioral["triggered"]),
            ml_flag=ml.review_flag if ml else None,
            scoring_status=ml.scoring_status if ml else None,
            evidence_quality=ml.evidence_quality if ml else None,
            review_status=status,
        )
        out.append(
            {
                "attempt_id": attempt.id,
                "student_name": attempt.student.full_name,
                "enrollment_number": profile.enrollment_number if profile else None,
                "teacher_name": attempt.exam.teacher.full_name if attempt.exam.teacher else None,
                "course_code": attempt.exam.course.code if attempt.exam.course else None,
                "exam_id": attempt.exam_id,
                "exam_title": attempt.exam.title,
                "obtained_marks": attempt.obtained_marks,
                "total_marks": attempt.total_marks,
                "model_score": ml.score if ml else None,
                "review_flag": ml.review_flag if ml else None,
                "evidence_quality": ml.evidence_quality if ml else None,
                "scoring_status": ml.scoring_status if ml else None,
                "review_status": status,
                "submitted_at": attempt.submitted_at,
                "tab_away_events": (behavioral.get("metrics") or {}).get("tab_away_events"),
                "behavioral": behavioral,
                "review_alert": alert,
                "queue_reason": "; ".join(behavioral.get("reasons") or [])
                or alert["label"],
            }
        )
    if dirty:
        db.commit()
    return out
