"""Admin operations for teacher accounts. Academic history is never deleted."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models.entities import (
    ActionToken,
    AuthSession,
    Exam,
    ExamAttempt,
    ManualReview,
    QuestionBankQuestion,
    ReviewHistory,
    StudentImportBatch,
    TeacherCourseMembership,
    User,
)
from app.models.enums import UserRole
from app.services.account_tokens import invalidate_unused


def require_teacher_account(db: Session, teacher_id: str) -> User:
    teacher = db.get(User, teacher_id)
    if teacher is None or teacher.role != UserRole.TEACHER.value:
        raise HTTPException(status_code=404, detail="Teacher not found")
    return teacher


def academic_blockers(db: Session, teacher: User) -> dict[str, int]:
    teacher_id = teacher.id
    attempt_count = db.query(ExamAttempt).join(Exam, Exam.id == ExamAttempt.exam_id).filter(Exam.teacher_id == teacher_id).count()
    return {
        "questions": db.query(QuestionBankQuestion).filter(QuestionBankQuestion.teacher_id == teacher_id).count(),
        "exams": db.query(Exam).filter(Exam.teacher_id == teacher_id).count(),
        "attempts": attempt_count,
        "reviews": db.query(ManualReview).filter(ManualReview.teacher_id == teacher_id).count(),
        "review_history": db.query(ReviewHistory).filter(ReviewHistory.teacher_id == teacher_id).count(),
        "imports": db.query(StudentImportBatch).filter(StudentImportBatch.teacher_id == teacher_id).count(),
    }


def can_delete_teacher(blockers: dict[str, int]) -> bool:
    return not any(blockers.values())


def update_teacher_profile(db: Session, teacher: User, full_name: str, email: str) -> User:
    name = full_name.strip()
    email_n = email.lower().strip()
    if not name or "@" not in email_n:
        raise HTTPException(status_code=400, detail="Enter a name and a valid email address")
    taken = db.query(User).filter(User.email == email_n, User.id != teacher.id).one_or_none()
    if taken is not None:
        raise HTTPException(status_code=409, detail="A user with this email already exists")
    teacher.full_name = name
    teacher.email = email_n
    db.commit()
    db.refresh(teacher)
    return teacher


def deactivate_teacher(db: Session, teacher: User) -> User:
    """Keep exams, questions, attempts, and courses. Stop sign-in and invitations."""
    teacher.is_active = False
    now = utcnow()
    for session in db.query(AuthSession).filter(AuthSession.user_id == teacher.id, AuthSession.revoked_at.is_(None)).all():
        session.revoked_at = now
    invalidate_unused(db, teacher, "ACTIVATE")
    invalidate_unused(db, teacher, "RESET")
    for membership in (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.teacher_id == teacher.id, TeacherCourseMembership.status == "ACTIVE")
        .all()
    ):
        membership.status = "REVOKED"
    db.commit()
    db.refresh(teacher)
    return teacher


def delete_teacher_account(db: Session, teacher: User) -> dict:
    blockers = academic_blockers(db, teacher)
    if not can_delete_teacher(blockers):
        kept = ", ".join(f"{count} {name}" for name, count in blockers.items() if count)
        raise HTTPException(
            status_code=409,
            detail=f"This teacher has academic records ({kept}) and was not deleted. Deactivate the account instead.",
        )
    from app.models.entities import EmailOperation

    db.query(TeacherCourseMembership).filter(TeacherCourseMembership.teacher_id == teacher.id).delete(synchronize_session=False)
    db.query(EmailOperation).filter(EmailOperation.user_id == teacher.id).delete(synchronize_session=False)
    db.query(ActionToken).filter(ActionToken.user_id == teacher.id).delete(synchronize_session=False)
    db.query(AuthSession).filter(AuthSession.user_id == teacher.id).delete(synchronize_session=False)
    db.delete(teacher)
    db.commit()
    return {"ok": True, "status": "deleted"}
