from __future__ import annotations

from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.security import iso_utc, new_token, optional_aware, option_label, utcnow
from app.models.entities import (
    AttemptAnswer,
    AttemptOption,
    AttemptQuestion,
    Exam,
    ExamAssignment,
    ExamAttempt,
    ExamQuestion,
    User,
)
from app.models.enums import AttemptStatus, ExamStatus
from app.services.exam_service import exam_is_available, student_may_access_exam
from app.services.feature_engineering import extract_and_store_features
from app.services.grading import grade_attempt
from app.services.randomization import build_attempt_mapping
from app.services.scoring import score_attempt


def start_or_resume(db: Session, student: User, exam_id: str) -> ExamAttempt:
    exam = (
        db.query(Exam)
        .options(joinedload(Exam.questions).joinedload(ExamQuestion.options))
        .filter(Exam.id == exam_id)
        .one_or_none()
    )
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.status == ExamStatus.DRAFT.value or not student_may_access_exam(db, student, exam):
        raise HTTPException(status_code=403, detail="You are not assigned to this exam")
    existing = (
        db.query(ExamAttempt)
        .filter(ExamAttempt.exam_id == exam_id, ExamAttempt.student_id == student.id)
        .one_or_none()
    )
    if existing is not None:
        if existing.status == AttemptStatus.IN_PROGRESS.value:
            maybe_expire(db, existing)
        return existing
    from app.services.access import student_in_offering, student_is_enrolled

    if exam.offering_id and not student_in_offering(db, student.id, exam.offering_id):
        raise HTTPException(status_code=403, detail="You are not enrolled in this course offering")
    if exam.offering_id is None and exam.course_id and not student_is_enrolled(db, student.id, exam.course_id):
        raise HTTPException(status_code=403, detail="You are not enrolled in this course")
    if exam.status != ExamStatus.PUBLISHED.value:
        raise HTTPException(status_code=403, detail="Exam is not available")
    if not exam_is_available(exam):
        raise HTTPException(status_code=403, detail="Exam is outside the availability window")

    now = utcnow()
    deadline = now + timedelta(minutes=exam.duration_minutes)
    end = optional_aware(exam.availability_end_at)
    if end is not None and end < deadline:
        deadline = end

    exam_questions = list(exam.questions)
    if not exam_questions:
        raise HTTPException(status_code=400, detail="Exam has no questions")

    fingerprints = {
        row[0]
        for row in db.query(ExamAttempt.question_option_order_fingerprint)
        .filter(ExamAttempt.exam_id == exam.id)
        .all()
    }
    attempt_questions, fingerprint = build_attempt_mapping(exam_questions, fingerprints)
    attempt = ExamAttempt(
        exam_id=exam.id,
        student_id=student.id,
        public_ref=new_token(18),
        status=AttemptStatus.IN_PROGRESS.value,
        started_at=now,
        deadline_at=deadline,
        question_option_order_fingerprint=fingerprint,
    )
    attempt.questions = attempt_questions
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam_id, ExamAttempt.student_id == student.id)
            .one_or_none()
        )
        if existing is None:
            raise
        return existing
    db.refresh(attempt)
    return attempt


def get_student_attempt(db: Session, student: User, attempt_ref: str) -> ExamAttempt:
    attempt = (
        db.query(ExamAttempt)
        .options(
            joinedload(ExamAttempt.exam).joinedload(Exam.course),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.options).joinedload(AttemptOption.exam_option),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.exam_question),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.answer),
        )
        .filter(ExamAttempt.public_ref == attempt_ref, ExamAttempt.student_id == student.id)
        .one_or_none()
    )
    if attempt is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    maybe_expire(db, attempt)
    return attempt


def maybe_expire(db: Session, attempt: ExamAttempt) -> ExamAttempt:
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        return attempt
    deadline = optional_aware(attempt.deadline_at)
    if deadline is not None and utcnow() >= deadline:
        finalize_attempt(db, attempt, expired=True)
    return attempt


def save_answer(db: Session, student: User, attempt_ref: str, question_ref: str, option_ref: str) -> AttemptAnswer:
    attempt = get_student_attempt(db, student, attempt_ref)
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        raise HTTPException(status_code=409, detail="Attempt is no longer accepting answers")
    deadline = optional_aware(attempt.deadline_at)
    if deadline is not None and utcnow() >= deadline:
        finalize_attempt(db, attempt, expired=True)
        raise HTTPException(status_code=409, detail="Time expired")
    aq = next((q for q in attempt.questions if q.public_ref == question_ref), None)
    if aq is None:
        raise HTTPException(status_code=404, detail="Question not found in this attempt")
    ao = next((o for o in aq.options if o.public_ref == option_ref), None)
    if ao is None:
        raise HTTPException(status_code=400, detail="Option does not belong to this question")
    answer = aq.answer
    if answer is None:
        answer = AttemptAnswer(
            attempt_question_id=aq.id,
            chosen_exam_question_option_id=ao.exam_question_option_id,
            changed_count=0,
        )
        db.add(answer)
    else:
        if answer.chosen_exam_question_option_id != ao.exam_question_option_id:
            answer.changed_count += 1
            answer.chosen_exam_question_option_id = ao.exam_question_option_id
        answer.saved_at = utcnow()
    db.commit()
    db.refresh(answer)
    return answer


def mark_for_review(db: Session, student: User, attempt_ref: str, question_ref: str, marked: bool) -> None:
    attempt = get_student_attempt(db, student, attempt_ref)
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        raise HTTPException(status_code=409, detail="Attempt is closed")
    aq = next((q for q in attempt.questions if q.public_ref == question_ref), None)
    if aq is None:
        raise HTTPException(status_code=404, detail="Question not found in this attempt")
    aq.marked_for_review = marked
    db.commit()


def submit_attempt(db: Session, student: User, attempt_ref: str) -> ExamAttempt:
    attempt = get_student_attempt(db, student, attempt_ref)
    if attempt.status in {AttemptStatus.SUBMITTED.value, AttemptStatus.EXPIRED.value}:
        return attempt
    finalize_attempt(db, attempt, expired=False)
    return attempt


def finalize_attempt(db: Session, attempt: ExamAttempt, expired: bool) -> ExamAttempt:
    if attempt.status != AttemptStatus.IN_PROGRESS.value:
        return attempt
    now = utcnow()
    obtained, total = grade_attempt(db, attempt)
    attempt.obtained_marks = obtained
    attempt.total_marks = total
    attempt.submitted_at = now
    attempt.status = AttemptStatus.EXPIRED.value if expired else AttemptStatus.SUBMITTED.value
    db.flush()
    extract_and_store_features(db, attempt)
    score_attempt(db, attempt)
    from app.services.behavioral_policy import assess_attempt

    assess_attempt(db, attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


def student_attempt_payload(attempt: ExamAttempt) -> dict:
    questions = sorted(attempt.questions, key=lambda q: q.display_position)
    selected_map = {}
    for q in questions:
        if q.answer is not None:
            match = next(
                (o for o in q.options if o.exam_question_option_id == q.answer.chosen_exam_question_option_id),
                None,
            )
            selected_map[q.id] = match.public_ref if match else None
        else:
            selected_map[q.id] = None
    now = utcnow()
    deadline = optional_aware(attempt.deadline_at)
    remaining = None
    if attempt.status == AttemptStatus.IN_PROGRESS.value and deadline is not None:
        remaining = max(0, int((deadline - now).total_seconds()))
    course = attempt.exam.course
    return {
        "attempt_ref": attempt.public_ref,
        "exam_id": attempt.exam_id,
        "exam_title": attempt.exam.title,
        "course_code": course.code if course else None,
        "course_title": course.title if course else None,
        "status": attempt.status,
        "server_time": iso_utc(now),
        "deadline_at": iso_utc(deadline),
        "started_at": iso_utc(attempt.started_at),
        "remaining_seconds": remaining,
        "answered_count": sum(1 for q in questions if selected_map[q.id]),
        "question_count": len(questions),
        "questions": [
            {
                "attempt_question_ref": q.public_ref,
                "display_number": q.display_position,
                "text": q.exam_question.frozen_text,
                "marks": q.exam_question.frozen_marks,
                "selected_attempt_option_ref": selected_map[q.id],
                "marked_for_review": bool(q.marked_for_review),
                "options": [
                    {
                        "attempt_option_ref": o.public_ref,
                        "label": option_label(o.display_position),
                        "text": o.exam_option.frozen_text if o.exam_option is not None else _option_text(o),
                    }
                    for o in sorted(q.options, key=lambda x: x.display_position)
                ],
            }
            for q in questions
        ],
    }


def _option_text(option: AttemptOption) -> str:
    return option.exam_option.frozen_text if getattr(option, "exam_option", None) else ""


def list_student_exams(db: Session, student: User, offering_id: str | None = None, course_id: str | None = None) -> list[dict]:
    from app.services.exam_service import student_exam_category, visible_exams_for_student

    exams = visible_exams_for_student(db, student)
    if offering_id:
        exams = [exam for exam in exams if exam.offering_id == offering_id]
    if course_id:
        exams = [exam for exam in exams if exam.course_id == course_id]
    attempts = {
        a.exam_id: a
        for a in db.query(ExamAttempt).filter(ExamAttempt.student_id == student.id).all()
    }
    out = []
    for exam in exams:
        attempt = attempts.get(exam.id)
        if attempt:
            maybe_expire(db, attempt)
            attempt = attempts.get(exam.id)
        category = student_exam_category(exam, attempt)
        out.append(
            {
                "exam_id": exam.id,
                "title": exam.title,
                "duration_minutes": exam.duration_minutes,
                "status": exam.status,
                "availability_start_at": iso_utc(exam.availability_start_at),
                "availability_end_at": iso_utc(exam.availability_end_at),
                "category": category,
                "can_start": category == "available",
                "can_resume": category == "in_progress",
                "results_released": exam.results_released,
                "course_id": exam.course_id,
                "offering_id": exam.offering_id,
                "course_code": exam.course.code if exam.course else None,
                "course_title": exam.course.title if exam.course else None,
                "teacher_name": exam.teacher.full_name if exam.teacher else None,
                "assignment_policy": exam.assignment_policy,
                "attempt_ref": attempt.public_ref if attempt else None,
                "attempt_status": attempt.status if attempt else "NOT_STARTED",
                "obtained_marks": attempt.obtained_marks if attempt and exam.results_released else None,
                "total_marks": attempt.total_marks if attempt and exam.results_released else None,
            }
        )
    order = {"in_progress": 0, "available": 1, "upcoming": 2, "submitted": 3, "closed": 4}
    out.sort(key=lambda row: (order.get(row["category"], 9), row["title"]))
    return out


def student_result(db: Session, student: User, attempt_ref: str) -> dict:
    attempt = get_student_attempt(db, student, attempt_ref)
    if attempt.status == AttemptStatus.IN_PROGRESS.value:
        raise HTTPException(status_code=409, detail="Attempt is still in progress")
    payload = {
        "attempt_ref": attempt.public_ref,
        "status": attempt.status,
        "submitted_at": iso_utc(attempt.submitted_at),
        "results_released": attempt.exam.results_released,
    }
    if attempt.exam.results_released:
        payload["obtained_marks"] = attempt.obtained_marks
        payload["total_marks"] = attempt.total_marks
    else:
        payload["message"] = "Your answers were submitted. Marks will appear after the teacher releases results."
    return payload


def load_attempt_with_options(db: Session, attempt_id: str) -> Optional[ExamAttempt]:
    return (
        db.query(ExamAttempt)
        .options(
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.options).joinedload(AttemptOption.exam_option),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.exam_question),
            joinedload(ExamAttempt.questions).joinedload(AttemptQuestion.answer),
            joinedload(ExamAttempt.exam),
        )
        .filter(ExamAttempt.id == attempt_id)
        .one_or_none()
    )
