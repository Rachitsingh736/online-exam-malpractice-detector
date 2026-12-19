from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.security import optional_aware, utcnow
from app.models.entities import (
    CourseOffering,
    Exam,
    ExamAssignment,
    ExamQuestion,
    ExamQuestionOption,
    QuestionBankOption,
    QuestionBankQuestion,
    StudentCourseEnrollment,
    User,
)
from app.models.enums import AssignmentPolicy, AttemptStatus, EnrollmentStatus, ExamStatus, UserRole
from app.services.access import (
    can_edit_question,
    can_manage_exam,
    can_manage_question,
    can_use_question,
    require_course_access,
    student_in_offering,
    student_is_enrolled,
    teacher_course_ids,
)

logger = logging.getLogger(__name__)

ELIGIBILITY_MESSAGES = {
    "removed": "A selected question was removed from the question bank.",
    "archived": "A selected question has been archived and cannot be added to a new exam.",
    "wrong_subject": "A selected question belongs to a different subject than this exam.",
    "not_shared": "A selected question is not shared with you for this exam.",
    "invalid_options": "A selected question does not have four valid options and exactly one correct answer.",
}


def validate_four_options(options: list[dict]) -> None:
    if len(options) != 4:
        raise HTTPException(status_code=400, detail="Each question must have exactly four options")
    texts = [str(opt.get("text", "")).strip() for opt in options]
    if any(not t for t in texts):
        raise HTTPException(status_code=400, detail="Option text cannot be empty")
    if len({t.lower() for t in texts}) != 4:
        raise HTTPException(status_code=400, detail="Options must be distinct")
    correct = [bool(opt.get("is_correct")) for opt in options]
    if sum(1 for c in correct if c) != 1:
        raise HTTPException(status_code=400, detail="Exactly one option must be marked correct")


def create_question(db: Session, teacher: User, payload) -> QuestionBankQuestion:
    validate_four_options([o.model_dump() for o in payload.options])
    course_id = getattr(payload, "course_id", None)
    if course_id:
        require_course_access(db, teacher, course_id)
    question = QuestionBankQuestion(
        teacher_id=teacher.id,
        course_id=course_id,
        text=payload.text.strip(),
        topic=payload.topic,
        difficulty=payload.difficulty,
        marks=payload.marks,
    )
    db.add(question)
    db.flush()
    for idx, option in enumerate(payload.options, start=1):
        db.add(
            QuestionBankOption(
                question_id=question.id,
                text=option.text.strip(),
                original_position=idx,
                is_correct=option.is_correct,
            )
        )
    db.commit()
    db.refresh(question)
    return question


def exam_question_block_reason(db: Session, teacher: User, question: QuestionBankQuestion | None, course_id: str | None) -> str | None:
    if question is None:
        return "removed"
    if question.archived_at is not None:
        return "archived"
    if course_id and question.course_id and question.course_id != course_id:
        return "wrong_subject"
    if course_id and not question.course_id:
        return "wrong_subject"
    if not can_use_question(db, teacher, question):
        return "not_shared"
    try:
        validate_four_options([{"text": o.text, "is_correct": o.is_correct} for o in question.options])
    except HTTPException:
        return "invalid_options"
    return None


def eligibility_error(db: Session, teacher: User, question: QuestionBankQuestion | None, question_id: str, reason: str) -> HTTPException:
    title = None
    if question is not None and can_use_question(db, teacher, question):
        title = question.text
    course_name = None
    if question is not None and question.course:
        course_name = question.course.code
    message = ELIGIBILITY_MESSAGES.get(reason, "One of your selected questions is no longer available for this exam.")
    if title:
        message = f"{message} Affected question: {title[:180]}"
    elif course_name and reason == "wrong_subject":
        message = f"{message} Review the questions for this subject before continuing."
    else:
        message = "One of your selected questions is no longer available for this exam. Review your question selection before continuing."
    logger.info("exam_question_ineligible question_id=%s reason=%s teacher_id=%s", question_id, reason, teacher.id)
    return HTTPException(
        status_code=400,
        detail={
            "code": "QUESTION_NOT_ELIGIBLE",
            "message": message,
            "reason": reason,
            "question_id": question_id,
            "question_title": title,
        },
    )


def update_question(db: Session, teacher: User, question_id: str, payload) -> QuestionBankQuestion:
    question = get_teacher_question(db, teacher, question_id)
    if not can_edit_question(db, teacher, question):
        raise HTTPException(status_code=403, detail="You can use this shared question on exams, but only the author can edit it")
    if question.archived_at is not None:
        raise HTTPException(status_code=400, detail="Archived questions cannot be edited")
    validate_four_options([o.model_dump() for o in payload.options])
    question.text = payload.text.strip()
    question.topic = payload.topic
    question.difficulty = payload.difficulty
    question.marks = payload.marks
    question.version += 1
    question.updated_at = utcnow()
    for existing in list(question.options):
        db.delete(existing)
    db.flush()
    for idx, option in enumerate(payload.options, start=1):
        db.add(
            QuestionBankOption(
                question_id=question.id,
                text=option.text.strip(),
                original_position=idx,
                is_correct=option.is_correct,
            )
        )
    db.commit()
    db.refresh(question)
    return question


def archive_question(db: Session, teacher: User, question_id: str) -> None:
    question = get_teacher_question(db, teacher, question_id)
    if not can_edit_question(db, teacher, question):
        raise HTTPException(status_code=403, detail="You can use this shared question on exams, but only the author can archive it")
    question.archived_at = utcnow()
    db.commit()


def get_teacher_question(db: Session, teacher: User, question_id: str) -> QuestionBankQuestion:
    question = (
        db.query(QuestionBankQuestion)
        .options(joinedload(QuestionBankQuestion.options))
        .filter(QuestionBankQuestion.id == question_id)
        .one_or_none()
    )
    if question is None or not can_manage_question(db, teacher, question):
        raise HTTPException(status_code=404, detail="Question not found")
    return question


def list_questions(
    db: Session,
    teacher: User,
    q: Optional[str],
    topic: Optional[str],
    include_archived: bool,
    course_id: Optional[str] = None,
    for_exam: bool = False,
):
    allowed = teacher_course_ids(db, teacher)
    query = db.query(QuestionBankQuestion).options(
        joinedload(QuestionBankQuestion.options),
        joinedload(QuestionBankQuestion.course),
    )
    if course_id:
        require_course_access(db, teacher, course_id)
        query = query.filter(QuestionBankQuestion.course_id == course_id)
    else:
        clauses = [QuestionBankQuestion.teacher_id == teacher.id]
        if allowed:
            clauses.append(QuestionBankQuestion.course_id.in_(allowed))
        query = query.filter(or_(*clauses))
    if not include_archived:
        query = query.filter(QuestionBankQuestion.archived_at.is_(None))
    if topic:
        query = query.filter(QuestionBankQuestion.topic == topic)
    if q:
        like = f"%{q}%"
        query = query.filter(QuestionBankQuestion.text.ilike(like))
    rows = query.order_by(QuestionBankQuestion.created_at.desc()).all()
    if for_exam:
        target = course_id
        rows = [item for item in rows if exam_question_block_reason(db, teacher, item, target) is None]
    return rows


def create_exam(db: Session, teacher: User, payload) -> Exam:
    from app.services.academics import offering_for_course, teacher_offering_ids

    course_id = getattr(payload, "course_id", None)
    offering_id = getattr(payload, "offering_id", None)
    offering = None
    if offering_id:
        row = db.get(CourseOffering, offering_id)
        if row is None or row.status != "ACTIVE":
            raise HTTPException(status_code=404, detail="Course offering not found")
        assigned = teacher_offering_ids(db, teacher)
        if teacher.role != UserRole.ADMIN.value and assigned and offering_id not in assigned:
            raise HTTPException(status_code=403, detail="You are not assigned to that course offering")
        require_course_access(db, teacher, row.course_id)
        course_id = row.course_id
        offering = offering_for_course(db, teacher, row.course_id, offering_id)
    elif course_id:
        require_course_access(db, teacher, course_id)
        offering = offering_for_course(db, teacher, course_id, None)
    start = payload.availability_start_at
    end = payload.availability_end_at
    if start and end and end <= start:
        raise HTTPException(status_code=400, detail="The exam end time must be after the start time")
    identical = _reuse_identical_draft(db, teacher, payload, offering, course_id)
    if identical is not None:
        return identical
    exam = Exam(
        teacher_id=teacher.id,
        course_id=course_id,
        offering_id=offering.id if offering else None,
        title=payload.title.strip(),
        instructions=payload.instructions,
        duration_minutes=payload.duration_minutes,
        availability_start_at=payload.availability_start_at,
        availability_end_at=payload.availability_end_at,
        status=ExamStatus.DRAFT.value,
        assignment_policy=_normalize_assignment_policy(getattr(payload, "assignment_policy", None), offering is not None),
    )
    db.add(exam)
    db.flush()
    if payload.question_ids:
        _attach_live_questions(db, teacher, exam, payload.question_ids)
    db.commit()
    db.refresh(exam)
    return exam


def _reuse_identical_draft(db: Session, teacher: User, payload, offering, course_id: str | None) -> Exam | None:
    since = utcnow() - timedelta(minutes=10)
    offering_id = offering.id if offering else None
    candidates = (
        db.query(Exam)
        .options(joinedload(Exam.questions))
        .filter(
            Exam.teacher_id == teacher.id,
            Exam.title == payload.title.strip(),
            Exam.status == ExamStatus.DRAFT.value,
            Exam.duration_minutes == payload.duration_minutes,
            Exam.created_at >= since,
        )
        .all()
    )
    wanted = set(payload.question_ids or [])
    for exam in candidates:
        if exam.course_id != course_id:
            continue
        if exam.offering_id != offering_id:
            continue
        sources = {item.source_question_id for item in exam.questions}
        if sources == wanted:
            return exam
    return None


def get_teacher_exam(db: Session, teacher: User, exam_id: str) -> Exam:
    exam = (
        db.query(Exam)
        .options(
            joinedload(Exam.questions).joinedload(ExamQuestion.options),
            joinedload(Exam.assignments).joinedload(ExamAssignment.student),
            joinedload(Exam.course),
            joinedload(Exam.teacher),
            joinedload(Exam.offering).joinedload(CourseOffering.course),
            joinedload(Exam.offering).joinedload(CourseOffering.program),
            joinedload(Exam.offering).joinedload(CourseOffering.academic_year),
            joinedload(Exam.offering).joinedload(CourseOffering.semester),
            joinedload(Exam.offering).joinedload(CourseOffering.section),
            joinedload(Exam.offering).joinedload(CourseOffering.batch),
        )
        .filter(Exam.id == exam_id)
        .one_or_none()
    )
    if exam is None or not can_manage_exam(db, teacher, exam):
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


def update_exam(db: Session, teacher: User, exam_id: str, payload) -> Exam:
    exam = get_teacher_exam(db, teacher, exam_id)
    _require_draft(exam)
    if payload.title is not None:
        exam.title = payload.title.strip()
    if payload.instructions is not None:
        exam.instructions = payload.instructions
    if payload.duration_minutes is not None:
        exam.duration_minutes = payload.duration_minutes
    if payload.availability_start_at is not None or payload.availability_end_at is not None:
        exam.availability_start_at = payload.availability_start_at
        exam.availability_end_at = payload.availability_end_at
    db.commit()
    db.refresh(exam)
    return exam


def add_questions_to_exam(db: Session, teacher: User, exam_id: str, question_ids: list[str]) -> Exam:
    exam = get_teacher_exam(db, teacher, exam_id)
    _require_draft(exam)
    _attach_live_questions(db, teacher, exam, question_ids)
    db.commit()
    return get_teacher_exam(db, teacher, exam_id)


def remove_exam_question(db: Session, teacher: User, exam_id: str, exam_question_id: str) -> None:
    exam = get_teacher_exam(db, teacher, exam_id)
    _require_draft(exam)
    eq = next((q for q in exam.questions if q.id == exam_question_id), None)
    if eq is None:
        raise HTTPException(status_code=404, detail="Exam question not found")
    db.delete(eq)
    db.commit()


def assign_students(db: Session, teacher: User, exam_id: str, student_ids: list[str], assignment_policy: str | None = None) -> Exam:
    exam = get_teacher_exam(db, teacher, exam_id)
    policy = _normalize_assignment_policy(assignment_policy or exam.assignment_policy, bool(exam.offering_id))
    exam.assignment_policy = policy
    if policy == AssignmentPolicy.ALL_ENROLLED.value:
        student_ids = _roster_student_ids(db, exam)
        if not student_ids:
            raise HTTPException(status_code=400, detail="No active enrollments in this offering to assign")
    elif not student_ids:
        raise HTTPException(status_code=400, detail="Select at least one enrolled student")
    if exam.offering_id:
        not_enrolled = [sid for sid in student_ids if not student_in_offering(db, sid, exam.offering_id)]
        if not_enrolled:
            raise HTTPException(status_code=400, detail="Students must be enrolled in this course offering")
    elif exam.course_id:
        not_enrolled = [sid for sid in student_ids if not student_is_enrolled(db, sid, exam.course_id)]
        if not_enrolled:
            raise HTTPException(status_code=400, detail="Students must be enrolled in the exam course")
    students = db.query(User).filter(User.id.in_(student_ids), User.role == UserRole.STUDENT.value, User.is_active.is_(True)).all()
    found = {s.id for s in students}
    missing = [sid for sid in student_ids if sid not in found]
    if missing:
        raise HTTPException(status_code=400, detail="One or more student IDs are invalid or inactive")
    existing = {a.student_id for a in exam.assignments}
    for student in students:
        if student.id not in existing:
            db.add(ExamAssignment(exam_id=exam.id, student_id=student.id))
    db.commit()
    return get_teacher_exam(db, teacher, exam_id)


def _revalidate_attached_questions(db: Session, teacher: User, exam: Exam) -> None:
    for eq in exam.questions:
        bank = None
        if eq.source_question_id:
            bank = (
                db.query(QuestionBankQuestion)
                .options(joinedload(QuestionBankQuestion.options), joinedload(QuestionBankQuestion.course))
                .filter(QuestionBankQuestion.id == eq.source_question_id)
                .one_or_none()
            )
        reason = exam_question_block_reason(db, teacher, bank, exam.course_id)
        if reason:
            raise eligibility_error(db, teacher, bank, eq.source_question_id or eq.id, reason)


def publish_exam(db: Session, teacher: User, exam_id: str) -> Exam:
    exam = get_teacher_exam(db, teacher, exam_id)
    _require_draft(exam)
    if not exam.questions:
        raise HTTPException(status_code=400, detail="Exam must include at least one question")
    if exam.assignment_policy == AssignmentPolicy.ALL_ENROLLED.value:
        if not _roster_student_ids(db, exam) and not exam.assignments:
            raise HTTPException(status_code=400, detail="Assign the offering roster before publishing")
    elif not exam.assignments:
        raise HTTPException(status_code=400, detail="Assign at least one student before publishing")
    _revalidate_attached_questions(db, teacher, exam)
    for eq in exam.questions:
        if len(eq.options) != 4:
            raise HTTPException(status_code=400, detail="Every exam question must have four frozen options")
        if sum(1 for o in eq.options if o.is_correct) != 1:
            raise HTTPException(status_code=400, detail="Every exam question must have exactly one correct option")
    exam.status = ExamStatus.PUBLISHED.value
    exam.published_at = utcnow()
    from app.services.behavioral_policy import snapshot_policy_on_publish

    snapshot_policy_on_publish(db, exam)
    from app.services.audit import record_audit

    record_audit(db, teacher.id, "exam_published", "exam", exam.id, f"Published {exam.title[:180]}")
    db.commit()
    return get_teacher_exam(db, teacher, exam_id)


def close_exam(db: Session, teacher: User, exam_id: str) -> Exam:
    exam = get_teacher_exam(db, teacher, exam_id)
    if exam.status != ExamStatus.PUBLISHED.value:
        raise HTTPException(status_code=400, detail="Only published exams can be closed")
    exam.status = ExamStatus.CLOSED.value
    db.commit()
    return get_teacher_exam(db, teacher, exam_id)


def release_results(db: Session, teacher: User, exam_id: str) -> Exam:
    exam = get_teacher_exam(db, teacher, exam_id)
    exam.results_released = True
    db.commit()
    return get_teacher_exam(db, teacher, exam_id)


def serialize_question(question: QuestionBankQuestion, *, teacher: User | None = None, db: Session | None = None) -> dict:
    return {
        "id": question.id,
        "text": question.text,
        "topic": question.topic,
        "difficulty": question.difficulty,
        "marks": question.marks,
        "version": question.version,
        "archived": question.archived_at is not None,
        "course_id": question.course_id,
        "course_code": question.course.code if question.course else None,
        "owned": teacher.id == question.teacher_id if teacher else None,
        "can_edit": bool(teacher and db and can_edit_question(db, teacher, question)),
        "options": [
            {
                "id": opt.id,
                "text": opt.text,
                "original_position": opt.original_position,
                "is_correct": opt.is_correct,
            }
            for opt in sorted(question.options, key=lambda o: o.original_position)
        ],
    }


def serialize_exam_offering(exam: Exam) -> dict | None:
    if not exam.offering:
        return None
    from app.services.academics import serialize_offering

    return serialize_offering(exam.offering)


def serialize_exam(exam: Exam) -> dict:
    questions = sorted(exam.questions, key=lambda q: q.initial_author_order)
    total_marks = sum(q.frozen_marks for q in questions)
    return {
        "id": exam.id,
        "title": exam.title,
        "instructions": exam.instructions,
        "duration_minutes": exam.duration_minutes,
        "availability_start_at": exam.availability_start_at,
        "availability_end_at": exam.availability_end_at,
        "status": exam.status,
        "results_released": exam.results_released,
        "created_at": exam.created_at,
        "published_at": exam.published_at,
        "course_id": exam.course_id,
        "offering_id": exam.offering_id,
        "course_code": exam.course.code if exam.course else None,
        "course_title": exam.course.title if exam.course else None,
        "offering": serialize_exam_offering(exam),
        "shuffle_questions": True,
        "shuffle_options": True,
        "assignment_policy": exam.assignment_policy or AssignmentPolicy.SELECTED.value,
        "teacher_name": exam.teacher.full_name if exam.teacher else None,
        "question_count": len(questions),
        "total_marks": total_marks,
        "assigned_student_ids": [a.student_id for a in exam.assignments],
        "assigned_students": [
            {"id": a.student.id, "full_name": a.student.full_name, "email": a.student.email}
            for a in exam.assignments
        ],
        "questions": [
            {
                "id": q.id,
                "source_question_id": q.source_question_id,
                "text": q.frozen_text,
                "marks": q.frozen_marks,
                "topic": q.topic,
                "difficulty": q.difficulty,
                "initial_author_order": q.initial_author_order,
                "options": [
                    {
                        "id": o.id,
                        "text": o.frozen_text,
                        "is_correct": o.is_correct,
                        "original_position": o.original_position,
                    }
                    for o in sorted(q.options, key=lambda x: x.original_position)
                ],
            }
            for q in questions
        ],
    }


def _require_draft(exam: Exam) -> None:
    if exam.status != ExamStatus.DRAFT.value:
        raise HTTPException(status_code=409, detail="Published exams cannot be edited; create a new exam instead")


def _attach_live_questions(db: Session, teacher: User, exam: Exam, question_ids: list[str]) -> None:
    existing_sources = {q.source_question_id for q in exam.questions}
    next_order = max((q.initial_author_order for q in exam.questions), default=0)
    for qid in question_ids:
        if qid in existing_sources:
            continue
        bank = (
            db.query(QuestionBankQuestion)
            .options(joinedload(QuestionBankQuestion.options), joinedload(QuestionBankQuestion.course))
            .filter(QuestionBankQuestion.id == qid)
            .one_or_none()
        )
        reason = exam_question_block_reason(db, teacher, bank, exam.course_id)
        if reason:
            raise eligibility_error(db, teacher, bank, qid, reason)
        next_order += 1
        eq = ExamQuestion(
            exam_id=exam.id,
            source_question_id=bank.id,
            frozen_text=bank.text,
            frozen_marks=bank.marks,
            topic=bank.topic,
            difficulty=bank.difficulty,
            initial_author_order=next_order,
        )
        db.add(eq)
        db.flush()
        for opt in sorted(bank.options, key=lambda o: o.original_position):
            db.add(
                ExamQuestionOption(
                    exam_question_id=eq.id,
                    source_option_id=opt.id,
                    frozen_text=opt.text,
                    is_correct=opt.is_correct,
                    original_position=opt.original_position,
                )
            )
        existing_sources.add(qid)


def exam_is_available(exam: Exam, now: Optional[datetime] = None) -> bool:
    now = now or utcnow()
    start = optional_aware(exam.availability_start_at)
    end = optional_aware(exam.availability_end_at)
    if start and now < start:
        return False
    if end and now > end:
        return False
    return exam.status == ExamStatus.PUBLISHED.value


def _normalize_assignment_policy(value: str | None, has_offering: bool) -> str:
    if value in {AssignmentPolicy.SELECTED.value, AssignmentPolicy.ALL_ENROLLED.value}:
        return value
    return AssignmentPolicy.ALL_ENROLLED.value if has_offering else AssignmentPolicy.SELECTED.value


def _roster_student_ids(db: Session, exam: Exam) -> list[str]:
    query = db.query(StudentCourseEnrollment.student_id).filter(StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
    if exam.offering_id:
        query = query.filter(StudentCourseEnrollment.offering_id == exam.offering_id)
    elif exam.course_id:
        query = query.filter(StudentCourseEnrollment.course_id == exam.course_id)
    else:
        return []
    return [row[0] for row in query.distinct().all()]


def student_may_access_exam(db: Session, student: User, exam: Exam) -> bool:
    if exam is None or exam.status == ExamStatus.DRAFT.value:
        return False
    if exam.offering_id and not student_in_offering(db, student.id, exam.offering_id):
        return False
    if exam.offering_id is None and exam.course_id and not student_is_enrolled(db, student.id, exam.course_id):
        return False
    policy = exam.assignment_policy or AssignmentPolicy.SELECTED.value
    if policy == AssignmentPolicy.ALL_ENROLLED.value:
        return True
    assigned = (
        db.query(ExamAssignment)
        .filter(ExamAssignment.exam_id == exam.id, ExamAssignment.student_id == student.id)
        .one_or_none()
    )
    return assigned is not None


def student_exam_category(exam: Exam, attempt, now: Optional[datetime] = None) -> str:
    now = now or utcnow()
    if attempt is not None and attempt.status == AttemptStatus.IN_PROGRESS.value:
        return "in_progress"
    if attempt is not None and attempt.status in {AttemptStatus.SUBMITTED.value, AttemptStatus.EXPIRED.value}:
        return "submitted"
    if exam.status == ExamStatus.CLOSED.value:
        return "closed"
    start = optional_aware(exam.availability_start_at)
    end = optional_aware(exam.availability_end_at)
    if exam.status != ExamStatus.PUBLISHED.value:
        return "closed"
    if start and now < start:
        return "upcoming"
    if end and now > end:
        return "closed"
    return "available"


def result_students_for_exam(db: Session, exam: Exam) -> list[User]:
    if exam.assignment_policy == AssignmentPolicy.ALL_ENROLLED.value:
        ids = _roster_student_ids(db, exam)
        assigned_ids = [a.student_id for a in exam.assignments]
        merged = list(dict.fromkeys([*ids, *assigned_ids]))
        if not merged:
            return []
        return db.query(User).filter(User.id.in_(merged)).all()
    return [a.student for a in exam.assignments]


def visible_exams_for_student(db: Session, student: User) -> list[Exam]:
    enrollments = (
        db.query(StudentCourseEnrollment)
        .filter(StudentCourseEnrollment.student_id == student.id, StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
        .all()
    )
    offering_ids = {row.offering_id for row in enrollments if row.offering_id}
    course_ids = {row.course_id for row in enrollments if row.course_id}
    assigned_ids = {
        row[0]
        for row in db.query(ExamAssignment.exam_id).filter(ExamAssignment.student_id == student.id).all()
    }
    query = db.query(Exam).options(joinedload(Exam.course), joinedload(Exam.teacher), joinedload(Exam.offering)).filter(Exam.status != ExamStatus.DRAFT.value)
    clauses = []
    if assigned_ids:
        clauses.append(Exam.id.in_(assigned_ids))
    if offering_ids:
        clauses.append((Exam.assignment_policy == AssignmentPolicy.ALL_ENROLLED.value) & (Exam.offering_id.in_(offering_ids)))
    if course_ids:
        clauses.append(
            (Exam.assignment_policy == AssignmentPolicy.ALL_ENROLLED.value)
            & (Exam.offering_id.is_(None))
            & (Exam.course_id.in_(course_ids))
        )
    if not clauses:
        return []
    exams = query.filter(or_(*clauses)).all()
    return [exam for exam in exams if student_may_access_exam(db, student, exam)]
