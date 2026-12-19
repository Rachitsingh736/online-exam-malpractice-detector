from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from fastapi.responses import Response, StreamingResponse
import io
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.dependencies import require_admin, require_student, require_teacher
from app.core.security import hash_password, new_token, utcnow
from app.db.session import get_db
from app.models.entities import (
    Course,
    Exam,
    ExamAttempt,
    ResultDownloadAudit,
    CourseOffering,
    StudentCourseEnrollment,
    StudentProfile,
    TeacherCourseMembership,
    TeacherOfferingAssignment,
    User,
)
from app.models.enums import AttemptStatus, CourseStatus, EnrollmentStatus, UserRole
from app.schemas.teacher import CourseCreateIn, EnrollExistingIn, StudentCreateIn
from app.services import student_mgmt
from app.services.access import require_course_access, teacher_course_ids
from app.services.pdf_results import build_result_pdf, issued_stamp, slug

teacher_portal = APIRouter(prefix="/teacher", tags=["portal"])
student_portal = APIRouter(prefix="/student", tags=["student-portal"])
admin_portal = APIRouter(prefix="/admin", tags=["admin"])


def _course_out(db: Session, course: Course, teacher: User | None = None) -> dict:
    student_count = (
        db.query(StudentCourseEnrollment)
        .filter(StudentCourseEnrollment.course_id == course.id, StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
        .count()
    )
    exam_count = db.query(Exam).filter(Exam.course_id == course.id).count()
    teachers = [
        {"id": m.teacher.id, "full_name": m.teacher.full_name, "role": m.membership_role}
        for m in db.query(TeacherCourseMembership)
        .options(joinedload(TeacherCourseMembership.teacher))
        .filter(TeacherCourseMembership.course_id == course.id, TeacherCourseMembership.status == "ACTIVE")
        .all()
    ]
    return {
        "id": course.id,
        "code": course.code,
        "title": course.title,
        "description": course.description,
        "semester": course.semester,
        "academic_year": course.academic_year,
        "status": course.status,
        "color": course.color,
        "icon": course.icon,
        "credits": course.credits,
        "department_id": course.department_id,
        "student_count": student_count,
        "exam_count": exam_count,
        "teachers": teachers,
    }


@teacher_portal.get("/courses")
def list_courses(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    ids = teacher_course_ids(db, teacher)
    if not ids:
        return []
    courses = db.query(Course).filter(Course.id.in_(ids)).order_by(Course.code).all()
    return [_course_out(db, c, teacher) for c in courses]


@teacher_portal.get("/courses/{course_id}")
def get_course(course_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    course = require_course_access(db, teacher, course_id)
    return _course_out(db, course, teacher)


@teacher_portal.post("/courses")
def create_course(payload: CourseCreateIn, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    if teacher.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=403, detail="Only an administrator can create courses")
    if db.query(Course).filter(func.lower(Course.code) == payload.code.strip().lower()).one_or_none():
        raise HTTPException(status_code=409, detail="A subject with that code already exists")
    course = Course(
        code=payload.code.upper(),
        title=payload.title,
        description=payload.description,
        semester=payload.semester,
        academic_year=payload.academic_year,
        status=CourseStatus.ACTIVE.value,
        color=payload.color,
        icon=payload.icon,
        department_id=payload.department_id,
        credits=payload.credits,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return _course_out(db, course, teacher)


@teacher_portal.get("/offerings")
def teacher_offerings(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.academics import list_offerings, serialize_offering, teacher_offering_ids

    assigned = teacher_offering_ids(db, teacher)
    rows = list_offerings(db)
    if teacher.role != UserRole.ADMIN.value:
        if assigned:
            rows = [row for row in rows if row.id in assigned and row.status == "ACTIVE"]
        else:
            allowed = teacher_course_ids(db, teacher)
            rows = [row for row in rows if row.course_id in allowed and row.status == "ACTIVE"]
    return [serialize_offering(row, db) for row in rows]


@teacher_portal.get("/offerings/{offering_id}/students")
def offering_students(offering_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.academics import teacher_offering_ids

    if teacher.role != UserRole.ADMIN.value:
        assigned = teacher_offering_ids(db, teacher)
        if assigned and offering_id not in assigned:
            raise HTTPException(status_code=403, detail="You are not assigned to that course offering")
    rows = (
        db.query(StudentCourseEnrollment)
        .options(joinedload(StudentCourseEnrollment.student).joinedload(User.profile))
        .filter(StudentCourseEnrollment.offering_id == offering_id, StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
        .all()
    )
    return [
        {
            "id": row.student.id,
            "full_name": row.student.full_name,
            "email": row.student.email,
            "is_active": row.student.is_active,
            "enrollment_status": row.status,
            "enrollment_number": row.student.profile.enrollment_number if row.student.profile else None,
        }
        for row in rows
    ]


@teacher_portal.get("/students")
def list_students(q: str | None = None, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.academics import teacher_offering_ids

    assigned = teacher_offering_ids(db, teacher)
    query = db.query(StudentCourseEnrollment).options(
        joinedload(StudentCourseEnrollment.student).joinedload(User.profile),
        joinedload(StudentCourseEnrollment.course),
    )
    if teacher.role != UserRole.ADMIN.value:
        if assigned:
            query = query.filter(StudentCourseEnrollment.offering_id.in_(assigned))
        else:
            ids = teacher_course_ids(db, teacher)
            if not ids:
                return []
            query = query.filter(StudentCourseEnrollment.course_id.in_(ids))
    enrollments = query.all()
    by_student: dict[str, User] = {}
    for e in enrollments:
        by_student[e.student_id] = e.student
    students = list(by_student.values())
    if q:
        needle = q.lower()
        students = [
            s
            for s in students
            if needle in s.full_name.lower()
            or needle in s.email.lower()
            or (s.profile and s.profile.enrollment_number and needle in s.profile.enrollment_number.lower())
        ]
    return [student_mgmt.serialize_student(db, s, teacher) for s in sorted(students, key=lambda u: u.full_name)]


@teacher_portal.get("/students/identity")
def student_identity(
    email: str | None = None,
    enrollment_number: str | None = None,
    offering_id: str | None = None,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    return student_mgmt.identity_preview(db, teacher, email, enrollment_number, offering_id)


@teacher_portal.post("/students")
def create_student(
    payload: StudentCreateIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    return student_mgmt.create_student(db, teacher, payload, background_tasks)


@teacher_portal.post("/students/enroll-existing")
def enroll_existing(
    payload: EnrollExistingIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    return student_mgmt.enroll_existing(
        db,
        teacher,
        payload.email,
        payload.enrollment_number,
        payload.course_ids,
        background_tasks,
        payload.offering_ids,
    )


@teacher_portal.get("/students/import/template")
def import_template(_: User = Depends(require_teacher)):
    from app.services.bulk_import import template_csv

    return StreamingResponse(
        io.BytesIO(template_csv().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="student_import_template.csv"'},
    )


@teacher_portal.post("/students/import/preview")
async def import_preview(
    course_id: str = Form(...),
    file: UploadFile = File(...),
    offering_id: str | None = Form(None),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    from app.services.bulk_import import preview_import

    content = await file.read()
    return preview_import(db, teacher, course_id, content, file.filename or "upload.csv", offering_id)


@teacher_portal.post("/students/import/confirm")
async def import_confirm(
    background_tasks: BackgroundTasks,
    course_id: str = Form(...),
    file: UploadFile = File(...),
    offering_id: str | None = Form(None),
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    from app.services.bulk_import import commit_import

    content = await file.read()
    return commit_import(db, teacher, course_id, content, file.filename or "upload.csv", background_tasks, offering_id)


@teacher_portal.get("/students/imports")
def import_history(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.bulk_import import list_imports

    return list_imports(db, teacher)


@teacher_portal.get("/students/{student_id}")
def student_detail(student_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    student = db.get(User, student_id)
    if student is None or student.role != UserRole.STUDENT.value:
        raise HTTPException(status_code=404, detail="Student not found")
    data = student_mgmt.serialize_student(db, student, teacher)
    if not data["enrollments"]:
        raise HTTPException(status_code=404, detail="Student not found")
    return data


@teacher_portal.get("/courses/{course_id}/students")
def course_roster(course_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return student_mgmt.roster(db, teacher, course_id)


@teacher_portal.post("/courses/{course_id}/enrollments/{student_id}/deactivate")
def deactivate(course_id: str, student_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    return student_mgmt.deactivate_enrollment(db, teacher, course_id, student_id)


@teacher_portal.post("/offerings/{offering_id}/enrollments/{student_id}/deactivate")
def deactivate_offering_enrollment(
    offering_id: str,
    student_id: str,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
):
    from app.models.entities import CourseOffering

    offering = db.get(CourseOffering, offering_id)
    if offering is None:
        raise HTTPException(status_code=404, detail="Course offering not found")
    return student_mgmt.deactivate_enrollment(db, teacher, offering.course_id, student_id, offering_id)


@teacher_portal.get("/students/{student_id}/attempts")
def student_exam_history(student_id: str, db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    from app.services.access import can_manage_exam

    student = db.get(User, student_id)
    if student is None or student.role != UserRole.STUDENT.value:
        raise HTTPException(status_code=404, detail="Student not found")
    attempts = (
        db.query(ExamAttempt)
        .options(joinedload(ExamAttempt.exam).joinedload(Exam.course))
        .filter(ExamAttempt.student_id == student_id)
        .all()
    )
    visible = [attempt for attempt in attempts if can_manage_exam(db, teacher, attempt.exam)]
    return [
        {
            "attempt_id": attempt.id,
            "exam_id": attempt.exam_id,
            "exam_title": attempt.exam.title,
            "course_code": attempt.exam.course.code if attempt.exam.course else None,
            "status": attempt.status,
            "submitted_at": attempt.submitted_at,
            "obtained_marks": attempt.obtained_marks if attempt.exam.results_released else None,
            "total_marks": attempt.total_marks if attempt.exam.results_released else None,
            "results_released": attempt.exam.results_released,
        }
        for attempt in visible
    ]


def _activation_delivery(info: dict) -> dict:
    return {
        "email_sent": info["email_sent"],
        "delivery": info["delivery"],
        "activation_path": info.get("activation_path"),
        "latest_email": info["email"],
    }


def _teacher_admin_out(db: Session, user: User) -> dict:
    from app.services.email_outbox import latest_email
    from app.services.teacher_admin import academic_blockers, can_delete_teacher

    memberships = (
        db.query(TeacherCourseMembership)
        .options(joinedload(TeacherCourseMembership.course))
        .filter(TeacherCourseMembership.teacher_id == user.id, TeacherCourseMembership.status == "ACTIVE")
        .all()
    )
    courses = sorted(
        ({"id": row.course.id, "code": row.course.code, "title": row.course.title} for row in memberships if row.course),
        key=lambda row: row["code"],
    )
    blockers = academic_blockers(db, user)
    if user.is_active:
        activation_status = "ACTIVE"
    elif user.must_change_password:
        activation_status = "PENDING"
    else:
        activation_status = "DEACTIVATED"
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "is_active": user.is_active,
        "activation_status": activation_status,
        "courses": courses,
        "blockers": blockers,
        "can_delete": can_delete_teacher(blockers),
        "latest_email": latest_email(db, user.id),
    }


@admin_portal.get("/teachers")
def admin_teachers(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(User).filter(User.role == UserRole.TEACHER.value).order_by(User.full_name).all()
    return [_teacher_admin_out(db, user) for user in rows]


@admin_portal.get("/courses")
def admin_courses(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return [_course_out(db, c, admin) for c in db.query(Course).order_by(Course.code).all()]


@admin_portal.post("/teachers")
def create_teacher(
    background_tasks: BackgroundTasks,
    full_name: str = Form(...),
    email: str = Form(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import ensure_link_base, queue_account_email

    ensure_link_base()
    email_n = email.lower().strip()
    if not full_name.strip() or "@" not in email_n:
        raise HTTPException(status_code=400, detail="Enter a name and a valid email address")
    if db.query(User).filter(User.email == email_n).one_or_none():
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    user = User(
        full_name=full_name.strip(),
        email=email_n,
        password_hash=hash_password(new_token(24)),
        role=UserRole.TEACHER.value,
        must_change_password=True,
        is_active=False,
    )
    db.add(user)
    db.flush()
    raw = issue_token(db, user, "ACTIVATE", hours=72)
    db.commit()
    db.refresh(user)
    info = queue_account_email(db, user, "ACTIVATE", raw, background_tasks)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "is_active": False,
        "activation_status": "PENDING",
        **_activation_delivery(info),
    }


@admin_portal.post("/teachers/{teacher_id}/activation")
def resend_teacher_activation(
    teacher_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import queue_account_email, resend_allowed

    teacher = db.get(User, teacher_id)
    if teacher is None or teacher.role != UserRole.TEACHER.value:
        raise HTTPException(status_code=404, detail="Teacher not found")
    if teacher.is_active:
        raise HTTPException(status_code=400, detail="This teacher has already activated their account")
    if not resend_allowed(db, teacher.id, "ACTIVATE"):
        raise HTTPException(status_code=429, detail="Too many invitation emails were queued. Wait before resending.")
    raw = issue_token(db, teacher, "ACTIVATE", hours=72, replace_existing=True)
    db.commit()
    info = queue_account_email(db, teacher, "ACTIVATE", raw, background_tasks)
    return {"id": teacher.id, "email": teacher.email, **_activation_delivery(info)}


@admin_portal.get("/notifications")
def list_notifications(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.models.entities import EmailOperation, ActionToken
    from app.core.security import optional_aware

    ops = db.query(EmailOperation).order_by(EmailOperation.created_at.desc()).limit(200).all()
    rows = []
    for op in ops:
        user = db.get(User, op.user_id) if op.user_id else None
        token = None
        if user:
            token = (
                db.query(ActionToken)
                .filter(ActionToken.user_id == user.id, ActionToken.purpose == op.purpose)
                .order_by(ActionToken.created_at.desc())
                .first()
            )
        expires = optional_aware(token.expires_at) if token else None
        rows.append(
            {
                "id": op.id,
                "user_id": op.user_id,
                "recipient": op.recipient,
                "full_name": user.full_name if user else None,
                "role": user.role if user else None,
                "account_active": user.is_active if user else None,
                "purpose": op.purpose,
                "status": op.status,
                "detail": op.public_detail,
                "attempt_count": op.attempt_count,
                "created_at": op.created_at,
                "updated_at": op.updated_at,
                "invitation_expires_at": expires,
                "invitation_consumed": bool(token and token.used_at),
                "can_retry": op.status == "FAILED",
            }
        )
    return rows


@admin_portal.post("/notifications/{operation_id}/retry")
def retry_notification(
    operation_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.models.entities import EmailOperation
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import queue_account_email, resend_allowed

    op = db.get(EmailOperation, operation_id)
    if op is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if op.status != "FAILED":
        raise HTTPException(status_code=400, detail="Only a failed delivery can be retried")
    user = db.get(User, op.user_id) if op.user_id else None
    if user is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if op.purpose == "ACTIVATE" and user.is_active:
        raise HTTPException(status_code=400, detail="This account is already active")
    if not resend_allowed(db, user.id, op.purpose):
        raise HTTPException(status_code=429, detail="Too many invitation emails were queued. Wait before resending.")
    raw = issue_token(db, user, op.purpose, hours=72 if op.purpose == "ACTIVATE" else 2, replace_existing=True)
    db.commit()
    info = queue_account_email(db, user, op.purpose, raw, background_tasks)
    return {"id": user.id, "email": user.email, **_activation_delivery(info)}


@admin_portal.post("/students/{student_id}/activation")
def resend_student_activation(
    student_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import queue_account_email, resend_allowed

    student = db.get(User, student_id)
    if student is None or student.role != UserRole.STUDENT.value:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.is_active:
        raise HTTPException(status_code=400, detail="This student has already activated their account")
    if not resend_allowed(db, student.id, "ACTIVATE"):
        raise HTTPException(status_code=429, detail="Too many invitation emails were queued. Wait before resending.")
    raw = issue_token(db, student, "ACTIVATE", hours=72, replace_existing=True)
    db.commit()
    info = queue_account_email(db, student, "ACTIVATE", raw, background_tasks)
    return {"id": student.id, "email": student.email, **_activation_delivery(info)}


@admin_portal.post("/students/{student_id}/activation/revoke")
def revoke_student_activation(student_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.services.account_tokens import invalidate_unused

    student = db.get(User, student_id)
    if student is None or student.role != UserRole.STUDENT.value:
        raise HTTPException(status_code=404, detail="Student not found")
    invalidate_unused(db, student, "ACTIVATE")
    db.commit()
    return {"ok": True, "student_id": student.id}


@admin_portal.get("/audit/downloads")
def audit_downloads(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(ResultDownloadAudit).order_by(ResultDownloadAudit.downloaded_at.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "attempt_id": r.attempt_id,
            "student_id": r.student_id,
            "filename": r.filename,
            "downloaded_at": r.downloaded_at,
        }
        for r in rows
    ]


@admin_portal.post("/teachers/{teacher_id}/courses/{course_id}")
def assign_teacher(
    teacher_id: str,
    course_id: str,
    role: str = "INSTRUCTOR",
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    teacher = db.get(User, teacher_id)
    course = db.get(Course, course_id)
    if teacher is None or course is None or teacher.role not in {UserRole.TEACHER.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=404, detail="Teacher or course not found")
    existing = (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.teacher_id == teacher_id, TeacherCourseMembership.course_id == course_id)
        .one_or_none()
    )
    status = "assigned"
    if existing is not None and existing.status == "ACTIVE":
        status = "already_assigned"
    elif existing is not None:
        existing.status = "ACTIVE"
        existing.membership_role = role
    else:
        db.add(TeacherCourseMembership(course_id=course_id, teacher_id=teacher_id, membership_role=role, status="ACTIVE"))
    db.commit()
    return {
        "ok": True,
        "status": status,
        "teacher_id": teacher.id,
        "teacher_name": teacher.full_name,
        "course_id": course.id,
        "course_code": course.code,
        "course_title": course.title,
    }


class TeacherProfileIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=255)


@admin_portal.patch("/teachers/{teacher_id}")
def update_teacher(teacher_id: str, payload: TeacherProfileIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.services.teacher_admin import require_teacher_account, update_teacher_profile

    teacher = require_teacher_account(db, teacher_id)
    updated = update_teacher_profile(db, teacher, payload.full_name, payload.email)
    return _teacher_admin_out(db, updated)


@admin_portal.post("/teachers/{teacher_id}/deactivate")
def deactivate_teacher_account(teacher_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.services.teacher_admin import deactivate_teacher, require_teacher_account

    teacher = require_teacher_account(db, teacher_id)
    updated = deactivate_teacher(db, teacher)
    return {"ok": True, "status": "deactivated", "teacher": _teacher_admin_out(db, updated)}


@admin_portal.delete("/teachers/{teacher_id}")
def delete_teacher(teacher_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.services.teacher_admin import delete_teacher_account, require_teacher_account

    teacher = require_teacher_account(db, teacher_id)
    return delete_teacher_account(db, teacher)


@admin_portal.delete("/teachers/{teacher_id}/courses/{course_id}")
def unassign_teacher(teacher_id: str, course_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    existing = (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.teacher_id == teacher_id, TeacherCourseMembership.course_id == course_id, TeacherCourseMembership.status == "ACTIVE")
        .one_or_none()
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="That teacher is not assigned to this course")
    existing.status = "REVOKED"
    db.commit()
    return {"ok": True, "status": "removed"}


@student_portal.get("/courses")
def student_courses(db: Session = Depends(get_db), student: User = Depends(require_student)):
    rows = (
        db.query(StudentCourseEnrollment)
        .options(
            joinedload(StudentCourseEnrollment.course),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.program),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.section),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.semester),
            joinedload(StudentCourseEnrollment.offering).joinedload(CourseOffering.academic_year),
        )
        .filter(StudentCourseEnrollment.student_id == student.id, StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
        .all()
    )
    from app.services.attempt_service import list_student_exams

    visible = list_student_exams(db, student)
    out = []
    for row in rows:
        if row.offering_id:
            assigned = (
                db.query(TeacherOfferingAssignment)
                .options(joinedload(TeacherOfferingAssignment.teacher))
                .filter(TeacherOfferingAssignment.offering_id == row.offering_id, TeacherOfferingAssignment.status == "ACTIVE")
                .all()
            )
            teacher_names = [item.teacher.full_name for item in assigned]
            exam_count = sum(1 for exam in visible if exam["offering_id"] == row.offering_id)
        else:
            teachers = (
                db.query(TeacherCourseMembership)
                .options(joinedload(TeacherCourseMembership.teacher))
                .filter(TeacherCourseMembership.course_id == row.course_id, TeacherCourseMembership.status == "ACTIVE")
                .all()
            )
            teacher_names = [m.teacher.full_name for m in teachers]
            exam_count = sum(1 for exam in visible if exam["course_id"] == row.course_id and not exam["offering_id"])
        offering = row.offering
        out.append(
            {
                "id": row.offering_id or row.course.id,
                "course_id": row.course.id,
                "code": row.course.code,
                "title": row.course.title,
                "color": row.course.color,
                "icon": row.course.icon,
                "teachers": teacher_names,
                "exam_count": exam_count,
                "enrolled_at": row.enrolled_at,
                "offering_id": row.offering_id,
                "program": offering.program.code if offering and offering.program else None,
                "section": offering.section.name if offering and offering.section else None,
                "semester": offering.semester.name if offering and offering.semester else None,
                "academic_year": offering.academic_year.label if offering and offering.academic_year else None,
            }
        )
    return out


@student_portal.get("/dashboard")
def student_dashboard(db: Session = Depends(get_db), student: User = Depends(require_student)):
    from app.services.attempt_service import list_student_exams

    exams = list_student_exams(db, student)
    courses = student_courses(db, student)
    released = [e for e in exams if e.get("results_released") and e.get("obtained_marks") is not None]
    avg = None
    if released:
        avg = round(sum(e["obtained_marks"] / e["total_marks"] * 100 for e in released if e["total_marks"]) / len(released), 1)
    return {
        "courses": len(courses),
        "upcoming": sum(1 for e in exams if e.get("can_start")),
        "available": sum(1 for e in exams if e.get("category") == "available"),
        "scheduled": sum(1 for e in exams if e.get("category") == "upcoming"),
        "in_progress": sum(1 for e in exams if e.get("category") == "in_progress"),
        "submitted": sum(1 for e in exams if e.get("category") == "submitted"),
        "closed": sum(1 for e in exams if e.get("category") == "closed"),
        "released_results": len(released),
        "average_percent": avg,
        "exams": exams,
        "course_cards": courses,
    }


@student_portal.get("/results")
def student_results(db: Session = Depends(get_db), student: User = Depends(require_student)):
    attempts = (
        db.query(ExamAttempt)
        .options(
            joinedload(ExamAttempt.exam).joinedload(Exam.course),
            joinedload(ExamAttempt.exam).joinedload(Exam.teacher),
            joinedload(ExamAttempt.exam).joinedload(Exam.offering).joinedload(CourseOffering.semester),
            joinedload(ExamAttempt.exam).joinedload(Exam.offering).joinedload(CourseOffering.academic_year),
        )
        .filter(ExamAttempt.student_id == student.id)
        .all()
    )
    rows = []
    for attempt in attempts:
        exam = attempt.exam
        released = exam.results_released
        pct = None
        if released and attempt.total_marks:
            pct = round(100.0 * (attempt.obtained_marks or 0) / attempt.total_marks, 1)
        rows.append(
            {
                "attempt_ref": attempt.public_ref,
                "exam_id": exam.id,
                "exam_title": exam.title,
                "course_code": exam.course.code if exam.course else None,
                "course_title": exam.course.title if exam.course else None,
                "teacher_name": exam.teacher.full_name if exam.teacher else None,
                "status": attempt.status,
                "submitted_at": attempt.submitted_at,
                "results_released": released,
                "obtained_marks": attempt.obtained_marks if released else None,
                "total_marks": attempt.total_marks if released else None,
                "percentage": pct,
                "download_available": released and attempt.status != AttemptStatus.IN_PROGRESS.value,
                "offering_id": exam.offering_id,
                "semester": exam.offering.semester.name if exam.offering and exam.offering.semester else None,
                "academic_year": exam.offering.academic_year.label if exam.offering and exam.offering.academic_year else None,
            }
        )
    return rows


@student_portal.get("/results/{attempt_ref}")
def student_result_detail(attempt_ref: str, db: Session = Depends(get_db), student: User = Depends(require_student)):
    from app.services.attempt_service import get_student_attempt, student_result

    return student_result(db, student, attempt_ref)


@student_portal.get("/results/{attempt_ref}/download")
def download_result(attempt_ref: str, db: Session = Depends(get_db), student: User = Depends(require_student)):
    from app.services.attempt_service import get_student_attempt

    attempt = get_student_attempt(db, student, attempt_ref)
    exam = attempt.exam
    if attempt.student_id != student.id:
        raise HTTPException(status_code=404, detail="Result not found")
    if attempt.status == AttemptStatus.IN_PROGRESS.value or not exam.results_released:
        raise HTTPException(status_code=403, detail="Result is not available yet")
    profile = db.get(StudentProfile, student.id)
    total = attempt.total_marks or 0
    obtained = attempt.obtained_marks or 0
    payload = {
        "student_name": student.full_name,
        "enrollment_number": profile.enrollment_number if profile else None,
        "course_code": exam.course.code if exam.course else "NA",
        "course_title": exam.course.title if exam.course else "Course",
        "instructor": exam.teacher.full_name if exam.teacher else "Instructor",
        "exam_title": exam.title,
        "submitted_at": str(attempt.submitted_at or ""),
        "duration_minutes": exam.duration_minutes,
        "question_count": len(attempt.questions),
        "obtained_marks": obtained,
        "total_marks": total,
        "percentage": (100.0 * obtained / total) if total else 0.0,
        "status": attempt.status,
        "attempt_ref": attempt.public_ref,
        "issued_at": issued_stamp(),
    }
    pdf = build_result_pdf(payload)
    filename = f"{slug(payload['course_code'])}-{slug(exam.title)}-{utcnow().date()}.pdf"
    db.add(ResultDownloadAudit(attempt_id=attempt.id, student_id=student.id, filename=filename))
    db.commit()
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
