from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import require_student
from app.core.security import iso_utc
from app.db.session import get_db
from app.models.entities import Exam, ExamAssignment, ExamAttempt, User
from app.schemas.student import AnswerIn, EventBatchIn, SubmitIn
from app.services import attempt_service
from app.services.behavior import ingest_events
from app.services.exam_service import exam_is_available

router = APIRouter(prefix="/student", tags=["student"])


@router.get("/exams")
def list_exams(
    offering_id: str | None = None,
    course_id: str | None = None,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
):
    return attempt_service.list_student_exams(db, student, offering_id=offering_id, course_id=course_id)


@router.get("/exams/{exam_id}/instructions")
def instructions(exam_id: str, db: Session = Depends(get_db), student: User = Depends(require_student)):
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    from app.services.exam_service import student_may_access_exam

    if exam.status == "DRAFT" or not student_may_access_exam(db, student, exam):
        raise HTTPException(status_code=403, detail="You are not assigned to this exam")
    existing = (
        db.query(ExamAttempt)
        .filter(ExamAttempt.exam_id == exam_id, ExamAttempt.student_id == student.id)
        .one_or_none()
    )
    if existing is not None:
        attempt_service.maybe_expire(db, existing)
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "instructions": exam.instructions,
        "duration_minutes": exam.duration_minutes,
        "availability_start_at": iso_utc(exam.availability_start_at),
        "availability_end_at": iso_utc(exam.availability_end_at),
        "status": exam.status,
        "available_now": exam_is_available(exam),
        "question_count": len(exam.questions),
        "existing_attempt": (
            {"attempt_ref": existing.public_ref, "status": existing.status} if existing else None
        ),
        "privacy_disclosure": (
            "This exam records browser-observable events inside the exam page only: question views, "
            "answer changes, tab visibility, window focus, idle gaps, copy/paste occurrence (never clipboard text), "
            "and connectivity retries. It cannot see other devices, rooms, or prove dishonest intent. "
            "Question and option order is randomized for each student and stays fixed for your attempt."
        ),
    }


@router.post("/exams/{exam_id}/start")
def start_exam(exam_id: str, db: Session = Depends(get_db), student: User = Depends(require_student)):
    attempt = attempt_service.start_or_resume(db, student, exam_id)
    attempt = attempt_service.get_student_attempt(db, student, attempt.public_ref)
    return attempt_service.student_attempt_payload(attempt)


@router.get("/attempts/{attempt_ref}")
def get_attempt(attempt_ref: str, db: Session = Depends(get_db), student: User = Depends(require_student)):
    attempt = attempt_service.get_student_attempt(db, student, attempt_ref)
    return attempt_service.student_attempt_payload(attempt)


@router.put("/attempts/{attempt_ref}/answers/{attempt_question_ref}")
def save_answer(
    attempt_ref: str,
    attempt_question_ref: str,
    payload: AnswerIn,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
):
    answer = attempt_service.save_answer(db, student, attempt_ref, attempt_question_ref, payload.attempt_option_ref)
    return {"ok": True, "changed_count": answer.changed_count, "saved_at": answer.saved_at}


@router.put("/attempts/{attempt_ref}/questions/{attempt_question_ref}/flag")
def flag_question(
    attempt_ref: str,
    attempt_question_ref: str,
    marked: bool = True,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
):
    attempt_service.mark_for_review(db, student, attempt_ref, attempt_question_ref, marked)
    return {"ok": True, "marked_for_review": marked}


@router.post("/attempts/{attempt_ref}/events/batch")
def events_batch(
    attempt_ref: str,
    payload: EventBatchIn,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
):
    attempt = attempt_service.get_student_attempt(db, student, attempt_ref)
    return ingest_events(db, attempt, payload.events)


@router.post("/attempts/{attempt_ref}/submit")
def submit(
    attempt_ref: str,
    db: Session = Depends(get_db),
    student: User = Depends(require_student),
    payload: SubmitIn | None = Body(default=None),
):
    attempt = attempt_service.get_student_attempt(db, student, attempt_ref)
    pending = payload.events if payload else []
    if pending:
        ingest_events(db, attempt, pending)
        attempt = attempt_service.get_student_attempt(db, student, attempt_ref)
    attempt = attempt_service.submit_attempt(db, student, attempt.public_ref)
    return attempt_service.student_result(db, student, attempt.public_ref)


@router.get("/attempts/{attempt_ref}/result")
def result(attempt_ref: str, db: Session = Depends(get_db), student: User = Depends(require_student)):
    return attempt_service.student_result(db, student, attempt_ref)
