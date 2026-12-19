"""One student login across offerings. Invitations are issued once per onboarding."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, new_token, utcnow
from app.models.entities import ActionToken, CourseOffering, StudentCourseEnrollment, StudentProfile, User
from app.models.enums import EnrollmentStatus, UserRole
from app.services.access import require_course_access
from app.services.academics import offering_for_course


def normalize_email(value: str | None) -> str | None:
    if not value:
        return None
    return value.strip().lower() or None


def normalize_enrollment(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned or None


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    shown = local[:1] if local else "*"
    return f"{shown}***@{domain}"


def _profile_by_enrollment(db: Session, enrollment: str) -> StudentProfile | None:
    return (
        db.query(StudentProfile)
        .filter(func.lower(StudentProfile.enrollment_number) == enrollment.lower())
        .one_or_none()
    )


@dataclass
class IdentityMatch:
    status: str
    user: User | None = None
    detail: str | None = None


def inspect_identity(db: Session, email: str | None, enrollment_number: str | None) -> IdentityMatch:
    email_n = normalize_email(email)
    enrollment_n = normalize_enrollment(enrollment_number)
    by_email = db.query(User).filter(User.email == email_n).one_or_none() if email_n else None
    by_enroll = _profile_by_enrollment(db, enrollment_n) if enrollment_n else None
    enroll_user = db.get(User, by_enroll.user_id) if by_enroll else None

    if by_email and by_email.role != UserRole.STUDENT.value:
        return IdentityMatch("role_conflict", by_email, "That email belongs to a staff account and cannot be enrolled as a student")
    if enroll_user and enroll_user.role != UserRole.STUDENT.value:
        return IdentityMatch("role_conflict", enroll_user, "That enrollment number belongs to a staff account")

    if by_email and enroll_user and by_email.id != enroll_user.id:
        return IdentityMatch(
            "conflict",
            None,
            "That email and enrollment number belong to different student records. An administrator must reconcile them.",
        )
    if by_email and by_email.profile and enrollment_n:
        existing_enr = normalize_enrollment(by_email.profile.enrollment_number)
        if existing_enr and existing_enr.lower() != enrollment_n.lower():
            return IdentityMatch(
                "conflict",
                by_email,
                "That email is already registered with a different enrollment number. An administrator must reconcile the identity.",
            )
    if enroll_user and email_n and enroll_user.email != email_n:
        return IdentityMatch(
            "conflict",
            enroll_user,
            "That enrollment number is already registered to a different email. An administrator must reconcile the identity.",
        )

    user = by_email or enroll_user
    if user:
        return IdentityMatch("match", user)
    return IdentityMatch("not_found")


def unused_activation(db: Session, user: User) -> ActionToken | None:
    from app.core.security import optional_aware

    now = utcnow()
    rows = (
        db.query(ActionToken)
        .filter(ActionToken.user_id == user.id, ActionToken.purpose == "ACTIVATE", ActionToken.used_at.is_(None))
        .order_by(ActionToken.created_at.desc())
        .all()
    )
    for row in rows:
        expires = optional_aware(row.expires_at)
        if expires is not None and expires > now:
            return row
    return None


def activation_state(db: Session, user: User) -> str:
    if user.is_active:
        return "not_needed"
    if not user.must_change_password:
        return "deactivated"
    if unused_activation(db, user):
        return "already_pending"
    return "invitation_expired"


def _resolve_targets(db: Session, teacher: User, course_ids: list[str], offering_ids: list[str] | None, offering_id: str | None) -> list[tuple[str, CourseOffering | None]]:
    chosen: list[tuple[str, CourseOffering | None]] = []
    if offering_ids:
        for oid in offering_ids:
            target = db.get(CourseOffering, oid)
            if target is None or target.status != "ACTIVE":
                raise HTTPException(status_code=404, detail="Course offering not found")
            require_course_access(db, teacher, target.course_id)
            chosen.append((target.course_id, offering_for_course(db, teacher, target.course_id, target.id)))
        return chosen
    if not course_ids:
        raise HTTPException(status_code=400, detail="Select at least one course offering")
    for cid in course_ids:
        require_course_access(db, teacher, cid)
        chosen.append((cid, offering_for_course(db, teacher, cid, offering_id if len(course_ids) == 1 else None)))
    return chosen


def _get_enrollment(db: Session, student_id: str, course_id: str, offering: CourseOffering | None) -> StudentCourseEnrollment | None:
    query = db.query(StudentCourseEnrollment).filter(
        StudentCourseEnrollment.student_id == student_id,
        StudentCourseEnrollment.course_id == course_id,
    )
    if offering is not None:
        query = query.filter(StudentCourseEnrollment.offering_id == offering.id)
    else:
        query = query.filter(StudentCourseEnrollment.offering_id.is_(None))
    return query.one_or_none()


def _apply_enrollment(db: Session, teacher: User, student: User, course_id: str, offering: CourseOffering | None) -> str:
    row = _get_enrollment(db, student.id, course_id, offering)
    if row is None:
        db.add(
            StudentCourseEnrollment(
                course_id=course_id,
                student_id=student.id,
                offering_id=offering.id if offering else None,
                status=EnrollmentStatus.ACTIVE.value,
                enrolled_by_id=teacher.id,
            )
        )
        return "enrolled"
    if row.status != EnrollmentStatus.ACTIVE.value:
        row.status = EnrollmentStatus.ACTIVE.value
        row.deactivated_at = None
        row.removed_by_id = None
        row.removal_reason = None
        row.enrolled_at = utcnow()
        row.enrolled_by_id = teacher.id
        return "reactivated"
    return "already_enrolled"


def add_or_enroll(
    db: Session,
    teacher: User,
    *,
    full_name: str | None,
    email: str | None,
    enrollment_number: str | None,
    course_ids: list[str],
    offering_ids: list[str] | None = None,
    offering_id: str | None = None,
    batch: str | None = None,
    semester: str | None = None,
    background_tasks: BackgroundTasks | None = None,
    allow_create: bool = True,
) -> dict:
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import ensure_link_base, queue_account_email
    from app.services.student_mgmt import serialize_student

    ensure_link_base()
    email_n = normalize_email(email)
    enrollment_n = normalize_enrollment(enrollment_number)
    if not email_n and not enrollment_n:
        raise HTTPException(status_code=400, detail="Enter an institutional email or enrollment number")
    targets = _resolve_targets(db, teacher, course_ids, offering_ids, offering_id)
    match = inspect_identity(db, email_n, enrollment_n)
    if match.status == "role_conflict":
        raise HTTPException(status_code=409, detail=match.detail)
    if match.status == "conflict":
        raise HTTPException(status_code=409, detail=match.detail)

    created = False
    student = match.user
    invite_raw: str | None = None
    if student is None:
        if not allow_create:
            raise HTTPException(status_code=404, detail="No matching student account")
        if not full_name or len(full_name.strip()) < 2:
            raise HTTPException(status_code=400, detail="Enter the student's full name to create an account")
        if not email_n:
            raise HTTPException(status_code=400, detail="An email is required to create a student account")
        nested = db.begin_nested()
        try:
            student = User(
                full_name=full_name.strip(),
                email=email_n,
                password_hash=hash_password(new_token(24)),
                role=UserRole.STUDENT.value,
                must_change_password=True,
                is_active=False,
            )
            db.add(student)
            db.flush()
            db.add(
                StudentProfile(
                    user_id=student.id,
                    enrollment_number=enrollment_n,
                    batch=batch,
                    semester=semester,
                )
            )
            db.flush()
            nested.commit()
            created = True
        except IntegrityError as exc:
            nested.rollback()
            recovered = inspect_identity(db, email_n, enrollment_n)
            if recovered.status != "match" or recovered.user is None:
                raise HTTPException(status_code=409, detail="That student identity could not be created because it conflicts with an existing record") from exc
            student = recovered.user
    else:
        if not student.is_active and not student.must_change_password:
            raise HTTPException(status_code=400, detail="This student account is deactivated. An administrator must restore it before enrollment.")
        if student.profile is None and enrollment_n:
            db.add(StudentProfile(user_id=student.id, enrollment_number=enrollment_n, batch=batch, semester=semester))
        elif student.profile and not student.profile.enrollment_number and enrollment_n:
            student.profile.enrollment_number = enrollment_n

    enrolled = reactivated = already = 0
    nested = db.begin_nested()
    try:
        for cid, offering in targets:
            result = _apply_enrollment(db, teacher, student, cid, offering)
            if result == "enrolled":
                enrolled += 1
            elif result == "reactivated":
                reactivated += 1
            else:
                already += 1
        if created:
            invite_raw = issue_token(db, student, "ACTIVATE", hours=72)
        nested.commit()
    except IntegrityError:
        nested.rollback()
        student = inspect_identity(db, email_n, enrollment_n).user or student
        enrolled = reactivated = already = 0
        for cid, offering in targets:
            result = _apply_enrollment(db, teacher, student, cid, offering)
            if result == "enrolled":
                enrolled += 1
            elif result == "reactivated":
                reactivated += 1
            else:
                already += 1
        created = False
        invite_raw = None
    db.commit()

    db.refresh(student)
    email_info = None
    if created and invite_raw:
        email_info = queue_account_email(db, student, "ACTIVATE", invite_raw, background_tasks)
        activation = "queued"
    else:
        activation = activation_state(db, student)
    outcome = "created" if created else ("already_enrolled" if already and not enrolled and not reactivated else "enrolled")
    return {
        "student": serialize_student(db, student, teacher),
        "created": created,
        "enrolled": enrolled,
        "reactivated": reactivated,
        "already_enrolled": already,
        "user_id": student.id,
        "activation": activation,
        "outcome": outcome,
        "email": email_info["email"] if email_info else None,
        "activation_path": email_info.get("activation_path") if email_info else None,
        "email_sent": bool(email_info and email_info.get("email_sent")),
        "delivery": email_info["delivery"] if email_info else "No activation message was sent for this enrollment.",
    }
