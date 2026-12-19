"""Institution structure. Existing course rows stay the subject catalog."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.security import utcnow
from app.models.entities import (
    AcademicTerm,
    AcademicYear,
    AdmissionBatch,
    Course,
    CourseOffering,
    Department,
    Institution,
    Program,
    SectionGroup,
    SemesterLevel,
    TeacherCourseMembership,
    TeacherOfferingAssignment,
    User,
)
from app.models.enums import UserRole


def _code(value: str) -> str:
    cleaned = value.strip().upper()
    if len(cleaned) < 2:
        raise HTTPException(status_code=400, detail="Enter a code of at least 2 characters")
    return cleaned


def institution(db: Session) -> Institution:
    row = db.query(Institution).order_by(Institution.created_at).first()
    if row is None:
        row = Institution(name="Institution", code="MAIN", updated_at=utcnow())
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def offering_key(course_id: str, program_id: str, year_id: str, term_id: str | None, semester_id: str | None, section_id: str | None, batch_id: str | None) -> str:
    return "|".join([course_id, program_id, year_id, term_id or "-", semester_id or "-", section_id or "-", batch_id or "-"])


def serialize_offering(row: CourseOffering, db: Session | None = None) -> dict:
    payload = {
        "id": row.id,
        "course_id": row.course_id,
        "course_code": row.course.code,
        "course_title": row.course.title,
        "program": row.program.name,
        "program_id": row.program_id,
        "academic_year": row.academic_year.label,
        "academic_year_id": row.academic_year_id,
        "term": row.term.name if row.term else None,
        "semester": row.semester.name if row.semester else None,
        "section": row.section.name if row.section else None,
        "batch": row.batch.label if row.batch else None,
        "status": row.status,
        "label": " / ".join(
            part
            for part in [
                row.course.code,
                row.program.code,
                row.semester.name if row.semester else None,
                row.section.name if row.section else None,
                row.academic_year.label,
            ]
            if part
        ),
    }
    if db is not None:
        from app.models.entities import Exam, StudentCourseEnrollment

        payload["student_count"] = (
            db.query(StudentCourseEnrollment)
            .filter(StudentCourseEnrollment.offering_id == row.id, StudentCourseEnrollment.status == "ACTIVE")
            .count()
        )
        payload["exam_count"] = db.query(Exam).filter(Exam.offering_id == row.id).count()
        assigned = (
            db.query(TeacherOfferingAssignment)
            .options(joinedload(TeacherOfferingAssignment.teacher))
            .filter(TeacherOfferingAssignment.offering_id == row.id, TeacherOfferingAssignment.status == "ACTIVE")
            .all()
        )
        payload["teachers"] = [item.teacher.full_name for item in assigned]
    return payload


def list_offerings(db: Session) -> list[CourseOffering]:
    return (
        db.query(CourseOffering)
        .options(
            joinedload(CourseOffering.course),
            joinedload(CourseOffering.program),
            joinedload(CourseOffering.academic_year),
            joinedload(CourseOffering.term),
            joinedload(CourseOffering.semester),
            joinedload(CourseOffering.section),
            joinedload(CourseOffering.batch),
        )
        .order_by(CourseOffering.created_at)
        .all()
    )


def create_named(db: Session, model, institution_id: str, **fields):
    row = model(institution_id=institution_id, status="ACTIVE", **fields)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def create_offering(db: Session, course_id: str, program_id: str, academic_year_id: str, term_id: str | None, semester_id: str | None, section_id: str | None, batch_id: str | None) -> CourseOffering:
    course = db.get(Course, course_id)
    program = db.get(Program, program_id)
    year = db.get(AcademicYear, academic_year_id)
    if course is None or program is None or year is None:
        raise HTTPException(status_code=404, detail="Course, program, or academic year was not found")
    if course.status != "ACTIVE":
        raise HTTPException(status_code=400, detail="Archived courses cannot receive a new offering")
    key = offering_key(course_id, program_id, academic_year_id, term_id, semester_id, section_id, batch_id)
    if db.query(CourseOffering).filter(CourseOffering.offering_key == key).one_or_none():
        raise HTTPException(status_code=409, detail="That course offering already exists")
    row = CourseOffering(
        course_id=course_id,
        program_id=program_id,
        academic_year_id=academic_year_id,
        term_id=term_id,
        semester_id=semester_id,
        section_id=section_id,
        batch_id=batch_id,
        offering_key=key,
        status="ACTIVE",
        updated_at=utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def assign_teacher(db: Session, offering_id: str, teacher_id: str) -> dict:
    offering = db.get(CourseOffering, offering_id)
    teacher = db.get(User, teacher_id)
    if offering is None or offering.status != "ACTIVE":
        raise HTTPException(status_code=404, detail="Course offering not found")
    if teacher is None or teacher.role != UserRole.TEACHER.value:
        raise HTTPException(status_code=404, detail="Teacher not found")
    existing = (
        db.query(TeacherOfferingAssignment)
        .filter(TeacherOfferingAssignment.offering_id == offering_id, TeacherOfferingAssignment.teacher_id == teacher_id)
        .one_or_none()
    )
    if existing and existing.status == "ACTIVE":
        return {"status": "already_assigned", "offering_id": offering_id, "teacher_id": teacher_id}
    if existing:
        existing.status = "ACTIVE"
    else:
        db.add(TeacherOfferingAssignment(offering_id=offering_id, teacher_id=teacher_id, status="ACTIVE"))
    membership = (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.course_id == offering.course_id, TeacherCourseMembership.teacher_id == teacher_id)
        .one_or_none()
    )
    if membership is None:
        db.add(
            TeacherCourseMembership(
                course_id=offering.course_id,
                teacher_id=teacher_id,
                membership_role="INSTRUCTOR",
                status="ACTIVE",
            )
        )
    elif membership.status != "ACTIVE":
        membership.status = "ACTIVE"
    db.commit()
    return {"status": "assigned", "offering_id": offering_id, "teacher_id": teacher_id}


def remove_teacher(db: Session, offering_id: str, teacher_id: str) -> dict:
    row = (
        db.query(TeacherOfferingAssignment)
        .filter(TeacherOfferingAssignment.offering_id == offering_id, TeacherOfferingAssignment.teacher_id == teacher_id)
        .one_or_none()
    )
    if row is None or row.status != "ACTIVE":
        raise HTTPException(status_code=404, detail="That teacher is not assigned to this offering")
    offering = db.get(CourseOffering, offering_id)
    row.status = "REVOKED"
    db.flush()
    remaining = (
        db.query(TeacherOfferingAssignment)
        .join(CourseOffering, CourseOffering.id == TeacherOfferingAssignment.offering_id)
        .filter(
            TeacherOfferingAssignment.teacher_id == teacher_id,
            TeacherOfferingAssignment.status == "ACTIVE",
            CourseOffering.course_id == offering.course_id,
            TeacherOfferingAssignment.id != row.id,
        )
        .count()
    )
    if remaining == 0 and offering is not None:
        membership = (
            db.query(TeacherCourseMembership)
            .filter(TeacherCourseMembership.course_id == offering.course_id, TeacherCourseMembership.teacher_id == teacher_id)
            .one_or_none()
        )
        if membership is not None:
            membership.status = "REVOKED"
    db.commit()
    return {"status": "removed", "offering_id": offering_id, "teacher_id": teacher_id}


def teacher_offering_ids(db: Session, teacher: User) -> set[str]:
    if teacher.role == UserRole.ADMIN.value:
        return {row[0] for row in db.query(CourseOffering.id).filter(CourseOffering.status == "ACTIVE").all()}
    rows = (
        db.query(TeacherOfferingAssignment.offering_id)
        .filter(TeacherOfferingAssignment.teacher_id == teacher.id, TeacherOfferingAssignment.status == "ACTIVE")
        .all()
    )
    return {row[0] for row in rows}


def offering_for_course(db: Session, teacher: User, course_id: str, offering_id: str | None = None) -> CourseOffering | None:
    query = db.query(CourseOffering).filter(CourseOffering.course_id == course_id, CourseOffering.status == "ACTIVE")
    if offering_id:
        row = query.filter(CourseOffering.id == offering_id).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Course offering not found")
        if teacher.role != UserRole.ADMIN.value and row.id not in teacher_offering_ids(db, teacher):
            allowed = teacher_offering_ids(db, teacher)
            if allowed:
                raise HTTPException(status_code=403, detail="You are not assigned to that course offering")
        return row
    assigned = teacher_offering_ids(db, teacher)
    rows = query.all()
    visible = [row for row in rows if teacher.role == UserRole.ADMIN.value or not assigned or row.id in assigned]
    if len(visible) == 1:
        return visible[0]
    if len(visible) > 1:
        raise HTTPException(status_code=400, detail="Choose a course offering. This subject is taught in more than one section.")
    return None
