from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.entities import (
    Course,
    Exam,
    QuestionBankQuestion,
    StudentCourseEnrollment,
    TeacherCourseMembership,
    User,
)
from app.models.enums import EnrollmentStatus, UserRole


def is_admin(user: User) -> bool:
    return user.role == UserRole.ADMIN.value


def teacher_course_ids(db: Session, teacher: User) -> set[str]:
    if is_admin(teacher):
        return {row[0] for row in db.query(Course.id).all()}
    rows = (
        db.query(TeacherCourseMembership.course_id)
        .filter(
            TeacherCourseMembership.teacher_id == teacher.id,
            TeacherCourseMembership.status == "ACTIVE",
        )
        .all()
    )
    return {row[0] for row in rows}


def require_course_access(db: Session, teacher: User, course_id: str) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if is_admin(teacher):
        return course
    if teacher.role not in {UserRole.TEACHER.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Teacher role required")
    membership = (
        db.query(TeacherCourseMembership)
        .filter(
            TeacherCourseMembership.course_id == course_id,
            TeacherCourseMembership.teacher_id == teacher.id,
            TeacherCourseMembership.status == "ACTIVE",
        )
        .one_or_none()
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this course")
    return course


def can_manage_exam(db: Session, teacher: User, exam: Exam) -> bool:
    if is_admin(teacher):
        return True
    if exam.teacher_id == teacher.id:
        return True
    from app.services.academics import teacher_offering_ids

    assigned = teacher_offering_ids(db, teacher)
    if exam.offering_id and assigned:
        return exam.offering_id in assigned
    if exam.course_id and exam.course_id in teacher_course_ids(db, teacher):
        return not (exam.offering_id and assigned)
    return False


def require_exam_access(db: Session, teacher: User, exam: Exam) -> Exam:
    if not can_manage_exam(db, teacher, exam):
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


def can_use_question(db: Session, teacher: User, question: QuestionBankQuestion) -> bool:
    """May include this bank item on an exam (shared subject bank)."""
    if is_admin(teacher):
        return True
    if question.teacher_id == teacher.id:
        return True
    if question.course_id and question.course_id in teacher_course_ids(db, teacher):
        return True
    return False


def can_edit_question(db: Session, teacher: User, question: QuestionBankQuestion) -> bool:
    if is_admin(teacher):
        return True
    return question.teacher_id == teacher.id


def can_manage_question(db: Session, teacher: User, question: QuestionBankQuestion) -> bool:
    return can_use_question(db, teacher, question)


def student_is_enrolled(db: Session, student_id: str, course_id: str) -> bool:
    row = (
        db.query(StudentCourseEnrollment)
        .filter(
            StudentCourseEnrollment.student_id == student_id,
            StudentCourseEnrollment.course_id == course_id,
            StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        .first()
    )
    return row is not None


def student_in_offering(db: Session, student_id: str, offering_id: str) -> bool:
    row = (
        db.query(StudentCourseEnrollment)
        .filter(
            StudentCourseEnrollment.student_id == student_id,
            StudentCourseEnrollment.offering_id == offering_id,
            StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        .first()
    )
    return row is not None
