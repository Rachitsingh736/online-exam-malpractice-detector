from __future__ import annotations

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.security import utcnow
from app.models.entities import CourseOffering, StudentCourseEnrollment, StudentProfile, User
from app.models.enums import EnrollmentStatus
from app.services.access import require_course_access
from app.services.student_identity import add_or_enroll, inspect_identity, mask_email, normalize_email, normalize_enrollment


def lookup_student(db: Session, email: str | None = None, enrollment_number: str | None = None) -> User | None:
    match = inspect_identity(db, normalize_email(email), normalize_enrollment(enrollment_number))
    if match.status == "match":
        return match.user
    return None


def create_student(db: Session, teacher: User, payload, background_tasks: BackgroundTasks | None = None) -> dict:
    return add_or_enroll(
        db,
        teacher,
        full_name=payload.full_name,
        email=payload.email,
        enrollment_number=payload.enrollment_number,
        course_ids=list(payload.course_ids or []),
        offering_ids=list(getattr(payload, "offering_ids", None) or []),
        offering_id=getattr(payload, "offering_id", None),
        batch=getattr(payload, "batch", None),
        semester=getattr(payload, "semester", None),
        background_tasks=background_tasks,
        allow_create=True,
    )


def enroll_existing(
    db: Session,
    teacher: User,
    email: str | None,
    enrollment_number: str | None,
    course_ids: list[str],
    background_tasks: BackgroundTasks | None = None,
    offering_ids: list[str] | None = None,
) -> dict:
    return add_or_enroll(
        db,
        teacher,
        full_name=None,
        email=email,
        enrollment_number=enrollment_number,
        course_ids=course_ids,
        offering_ids=offering_ids,
        background_tasks=background_tasks,
        allow_create=False,
    )


def identity_preview(db: Session, teacher: User, email: str | None, enrollment_number: str | None, offering_id: str | None = None) -> dict:
    from app.services.academics import teacher_offering_ids
    from app.services.access import teacher_course_ids

    match = inspect_identity(db, email, enrollment_number)
    if match.status == "not_found":
        return {"status": "not_found"}
    if match.status in {"conflict", "role_conflict"}:
        return {"status": match.status, "detail": match.detail}
    student = match.user
    assert student is not None
    allowed_courses = teacher_course_ids(db, teacher)
    assigned = teacher_offering_ids(db, teacher) if teacher.role != "ADMIN" else set()
    visible = False
    offering_status = None
    enrollments = db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.student_id == student.id).all()
    for row in enrollments:
        if row.course_id in allowed_courses and (teacher.role == "ADMIN" or not assigned or row.offering_id in assigned):
            visible = True
        if offering_id and row.offering_id == offering_id:
            offering_status = row.status
    profile = db.get(StudentProfile, student.id)
    email_value = student.email if visible else mask_email(student.email)
    return {
        "status": "match",
        "student": {
            "id": student.id,
            "full_name": student.full_name,
            "email": email_value,
            "email_masked": not visible,
            "enrollment_number": profile.enrollment_number if profile else None,
            "is_active": student.is_active,
            "pending_activation": (not student.is_active) and student.must_change_password,
            "offering_status": offering_status,
        },
    }


def deactivate_enrollment(db: Session, teacher: User, course_id: str, student_id: str, offering_id: str | None = None) -> dict:
    from app.models.entities import Exam, ExamAttempt
    from app.models.enums import AttemptStatus
    from app.services.academics import teacher_offering_ids
    from app.services.audit import record_audit

    require_course_access(db, teacher, course_id)
    assigned = teacher_offering_ids(db, teacher)
    if offering_id:
        if teacher.role != "ADMIN" and assigned and offering_id not in assigned:
            raise HTTPException(status_code=403, detail="You are not assigned to that course offering")
        row = (
            db.query(StudentCourseEnrollment)
            .filter(
                StudentCourseEnrollment.offering_id == offering_id,
                StudentCourseEnrollment.student_id == student_id,
            )
            .one_or_none()
        )
    else:
        matches = (
            db.query(StudentCourseEnrollment)
            .filter(StudentCourseEnrollment.course_id == course_id, StudentCourseEnrollment.student_id == student_id)
            .all()
        )
        if assigned and teacher.role != "ADMIN":
            matches = [item for item in matches if item.offering_id in assigned]
        if len(matches) > 1:
            raise HTTPException(status_code=400, detail="Choose the course offering to remove this student from")
        row = matches[0] if matches else None
    if row is None:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    in_progress = 0
    if row.offering_id:
        in_progress = (
            db.query(ExamAttempt)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .filter(
                Exam.offering_id == row.offering_id,
                ExamAttempt.student_id == student_id,
                ExamAttempt.status == AttemptStatus.IN_PROGRESS.value,
            )
            .count()
        )
    else:
        in_progress = (
            db.query(ExamAttempt)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .filter(
                Exam.course_id == course_id,
                ExamAttempt.student_id == student_id,
                ExamAttempt.status == AttemptStatus.IN_PROGRESS.value,
            )
            .count()
        )
    if in_progress:
        raise HTTPException(
            status_code=409,
            detail="This student has an in-progress exam in this offering. Wait until they submit or the attempt expires, then remove the enrollment. The attempt was not deleted.",
        )
    already = row.status != EnrollmentStatus.ACTIVE.value
    if not already:
        row.status = EnrollmentStatus.INACTIVE.value
        row.deactivated_at = utcnow()
        row.removed_by_id = teacher.id
        row.removal_reason = "Removed from offering by assigned teacher. The student account and exam history were kept."
        record_audit(
            db,
            teacher.id,
            "enrollment_removed",
            "enrollment",
            row.id,
            "Enrollment ended. The student account and exam history were kept.",
        )
        db.commit()
    return {
        "ok": True,
        "already_removed": already,
        "in_progress_attempts_kept": 0,
        "student_id": student_id,
        "offering_id": row.offering_id,
        "course_id": row.course_id,
    }


def serialize_student(db: Session, user: User, teacher: User, include_private: bool = True) -> dict:
    from app.services.access import teacher_course_ids
    from app.services.academics import teacher_offering_ids

    allowed = teacher_course_ids(db, teacher)
    enrollments = (
        db.query(StudentCourseEnrollment)
        .options(
            joinedload(StudentCourseEnrollment.course),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.program),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.section),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.academic_year),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.semester),
        )
        .filter(StudentCourseEnrollment.student_id == user.id)
        .all()
    )
    assigned = teacher_offering_ids(db, teacher) if teacher.role != "ADMIN" else set()
    visible = []
    for enrollment in enrollments:
        if enrollment.course_id not in allowed:
            continue
        if assigned and enrollment.offering_id not in assigned:
            continue
        visible.append(enrollment)
    profile = db.get(StudentProfile, user.id)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email if include_private else user.email,
        "is_active": user.is_active,
        "pending_activation": (not user.is_active) and user.must_change_password,
        "enrollment_number": profile.enrollment_number if profile else None,
        "batch": profile.batch if profile else None,
        "semester": profile.semester if profile else None,
        "enrollments": [
            {
                "course_id": e.course_id,
                "course_code": e.course.code,
                "course_title": e.course.title,
                "status": e.status,
                "enrolled_at": e.enrolled_at,
                "offering_id": e.offering_id,
                "program": e.offering.program.code if e.offering and e.offering.program else None,
                "section": e.offering.section.name if e.offering and e.offering.section else None,
                "academic_year": e.offering.academic_year.label if e.offering and e.offering.academic_year else None,
                "offering_semester": e.offering.semester.name if e.offering and e.offering.semester else None,
            }
            for e in visible
        ],
    }


def roster(db: Session, teacher: User, course_id: str) -> list[dict]:
    require_course_access(db, teacher, course_id)
    from app.services.academics import teacher_offering_ids

    rows = (
        db.query(StudentCourseEnrollment)
        .options(joinedload(StudentCourseEnrollment.student).joinedload(User.profile))
        .filter(StudentCourseEnrollment.course_id == course_id)
        .all()
    )
    assigned = teacher_offering_ids(db, teacher)
    if assigned and teacher.role != "ADMIN":
        rows = [row for row in rows if row.offering_id in assigned]
    out = []
    for e in rows:
        s = e.student
        profile = s.profile
        out.append(
            {
                "id": s.id,
                "full_name": s.full_name,
                "email": s.email,
                "enrollment_number": profile.enrollment_number if profile else None,
                "status": e.status,
                "enrolled_at": e.enrolled_at,
            }
        )
    return out
