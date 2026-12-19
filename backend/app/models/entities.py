from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utcnow
from app.db.base import Base


def new_id() -> str:
    return uuid.uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    sessions: Mapped[list[AuthSession]] = relationship(back_populates="user")
    questions: Mapped[list[QuestionBankQuestion]] = relationship(back_populates="teacher")
    exams: Mapped[list[Exam]] = relationship(back_populates="teacher")
    profile: Mapped[Optional[StudentProfile]] = relationship(back_populates="user", uselist=False)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)

    user: Mapped[User] = relationship(back_populates="sessions")


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("code", name="uq_course_code"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    semester: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    academic_year: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    credits: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    color: Mapped[str] = mapped_column(String(16), default="#5B5CE6", nullable=False)
    icon: Mapped[str] = mapped_column(String(40), default="book", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    memberships: Mapped[list[TeacherCourseMembership]] = relationship(back_populates="course")
    enrollments: Mapped[list[StudentCourseEnrollment]] = relationship(back_populates="course")
    exams: Mapped[list[Exam]] = relationship(back_populates="course")
    questions: Mapped[list[QuestionBankQuestion]] = relationship(back_populates="course")


class TeacherCourseMembership(Base):
    __tablename__ = "teacher_course_memberships"
    __table_args__ = (UniqueConstraint("course_id", "teacher_id", name="uq_course_teacher"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    membership_role: Mapped[str] = mapped_column(String(20), default="INSTRUCTOR", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    course: Mapped[Course] = relationship(back_populates="memberships")
    teacher: Mapped[User] = relationship()


class StudentCourseEnrollment(Base):
    __tablename__ = "student_course_enrollments"
    __table_args__ = (
        Index(
            "uq_offering_student",
            "offering_id",
            "student_id",
            unique=True,
            sqlite_where=text("offering_id IS NOT NULL"),
            postgresql_where=text("offering_id IS NOT NULL"),
        ),
        Index(
            "uq_legacy_course_student",
            "course_id",
            "student_id",
            unique=True,
            sqlite_where=text("offering_id IS NULL"),
            postgresql_where=text("offering_id IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    offering_id: Mapped[Optional[str]] = mapped_column(ForeignKey("course_offerings.id"), nullable=True, index=True)
    enrolled_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    removed_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    removal_reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    course: Mapped[Course] = relationship(back_populates="enrollments")
    offering: Mapped[Optional[CourseOffering]] = relationship()
    student: Mapped[User] = relationship(foreign_keys=[student_id])


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    enrollment_number: Mapped[Optional[str]] = mapped_column(String(40), unique=True, nullable=True, index=True)
    batch: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    semester: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    user: Mapped[User] = relationship(back_populates="profile")


class Institution(Base):
    __tablename__ = "institutions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("institution_id", "code", name="uq_department_code"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Program(Base):
    __tablename__ = "programs"
    __table_args__ = (UniqueConstraint("institution_id", "code", name="uq_program_code"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), nullable=False, index=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AcademicYear(Base):
    __tablename__ = "academic_years"
    __table_args__ = (UniqueConstraint("institution_id", "label", name="uq_academic_year_label"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AcademicTerm(Base):
    __tablename__ = "academic_terms"
    __table_args__ = (UniqueConstraint("academic_year_id", "name", name="uq_term_name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("academic_years.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SemesterLevel(Base):
    __tablename__ = "semester_levels"
    __table_args__ = (UniqueConstraint("program_id", "name", name="uq_semester_name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(ForeignKey("programs.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SectionGroup(Base):
    __tablename__ = "section_groups"
    __table_args__ = (UniqueConstraint("institution_id", "name", name="uq_section_name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdmissionBatch(Base):
    __tablename__ = "admission_batches"
    __table_args__ = (UniqueConstraint("institution_id", "label", name="uq_batch_label"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    institution_id: Mapped[str] = mapped_column(ForeignKey("institutions.id"), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CourseOffering(Base):
    """A subject taught to one program, term, semester, section, and batch."""

    __tablename__ = "course_offerings"
    __table_args__ = (UniqueConstraint("offering_key", name="uq_offering_key"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)
    program_id: Mapped[str] = mapped_column(ForeignKey("programs.id"), nullable=False, index=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("academic_years.id"), nullable=False, index=True)
    term_id: Mapped[Optional[str]] = mapped_column(ForeignKey("academic_terms.id"), nullable=True)
    semester_id: Mapped[Optional[str]] = mapped_column(ForeignKey("semester_levels.id"), nullable=True)
    section_id: Mapped[Optional[str]] = mapped_column(ForeignKey("section_groups.id"), nullable=True)
    batch_id: Mapped[Optional[str]] = mapped_column(ForeignKey("admission_batches.id"), nullable=True)
    offering_key: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    course: Mapped[Course] = relationship()
    program: Mapped[Program] = relationship()
    academic_year: Mapped[AcademicYear] = relationship()
    term: Mapped[Optional[AcademicTerm]] = relationship()
    semester: Mapped[Optional[SemesterLevel]] = relationship()
    section: Mapped[Optional[SectionGroup]] = relationship()
    batch: Mapped[Optional[AdmissionBatch]] = relationship()


class TeacherOfferingAssignment(Base):
    __tablename__ = "teacher_offering_assignments"
    __table_args__ = (UniqueConstraint("offering_id", "teacher_id", name="uq_offering_teacher"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"), nullable=False, index=True)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    offering: Mapped[CourseOffering] = relationship()
    teacher: Mapped[User] = relationship()


class QuestionBankQuestion(Base):
    __tablename__ = "question_bank_questions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    course_id: Mapped[Optional[str]] = mapped_column(ForeignKey("courses.id"), nullable=True, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    difficulty: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    marks: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    teacher: Mapped[User] = relationship(back_populates="questions")
    course: Mapped[Optional[Course]] = relationship(back_populates="questions")
    options: Mapped[list[QuestionBankOption]] = relationship(
        back_populates="question", cascade="all, delete-orphan", order_by="QuestionBankOption.original_position"
    )


class QuestionBankOption(Base):
    __tablename__ = "question_bank_options"
    __table_args__ = (UniqueConstraint("question_id", "original_position", name="uq_bank_option_pos"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank_questions.id"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    original_position: Mapped[int] = mapped_column(Integer, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    question: Mapped[QuestionBankQuestion] = relationship(back_populates="options")


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    course_id: Mapped[Optional[str]] = mapped_column(ForeignKey("courses.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    availability_start_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    availability_end_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False, index=True)
    results_released: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    offering_id: Mapped[Optional[str]] = mapped_column(ForeignKey("course_offerings.id"), nullable=True, index=True)
    assignment_policy: Mapped[str] = mapped_column(String(20), default="SELECTED", nullable=False)
    integrity_policy_snapshot_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    teacher: Mapped[User] = relationship(back_populates="exams")
    course: Mapped[Optional[Course]] = relationship(back_populates="exams")
    offering: Mapped[Optional["CourseOffering"]] = relationship()
    questions: Mapped[list[ExamQuestion]] = relationship(
        back_populates="exam", cascade="all, delete-orphan", order_by="ExamQuestion.initial_author_order"
    )
    assignments: Mapped[list[ExamAssignment]] = relationship(back_populates="exam", cascade="all, delete-orphan")
    attempts: Mapped[list[ExamAttempt]] = relationship(back_populates="exam")


class ExamQuestion(Base):
    __tablename__ = "exam_questions"
    __table_args__ = (UniqueConstraint("exam_id", "source_question_id", name="uq_exam_source_question"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    exam_id: Mapped[str] = mapped_column(ForeignKey("exams.id"), nullable=False, index=True)
    source_question_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    frozen_text: Mapped[str] = mapped_column(Text, nullable=False)
    frozen_marks: Mapped[int] = mapped_column(Integer, nullable=False)
    topic: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    difficulty: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    initial_author_order: Mapped[int] = mapped_column(Integer, nullable=False)

    exam: Mapped[Exam] = relationship(back_populates="questions")
    options: Mapped[list[ExamQuestionOption]] = relationship(
        back_populates="exam_question", cascade="all, delete-orphan", order_by="ExamQuestionOption.original_position"
    )


class ExamQuestionOption(Base):
    __tablename__ = "exam_question_options"
    __table_args__ = (UniqueConstraint("exam_question_id", "source_option_id", name="uq_exam_source_option"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    exam_question_id: Mapped[str] = mapped_column(ForeignKey("exam_questions.id"), nullable=False, index=True)
    source_option_id: Mapped[str] = mapped_column(String(32), nullable=False)
    frozen_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    original_position: Mapped[int] = mapped_column(Integer, nullable=False)

    exam_question: Mapped[ExamQuestion] = relationship(back_populates="options")


class ExamAssignment(Base):
    __tablename__ = "exam_assignments"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", name="uq_exam_student"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    exam_id: Mapped[str] = mapped_column(ForeignKey("exams.id"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    exam: Mapped[Exam] = relationship(back_populates="assignments")
    student: Mapped[User] = relationship()


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", name="uq_attempt_exam_student"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    exam_id: Mapped[str] = mapped_column(ForeignKey("exams.id"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    public_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="IN_PROGRESS", nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    total_marks: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    obtained_marks: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    question_option_order_fingerprint: Mapped[str] = mapped_column(Text, nullable=False)

    exam: Mapped[Exam] = relationship(back_populates="attempts")
    student: Mapped[User] = relationship()
    questions: Mapped[list[AttemptQuestion]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan", order_by="AttemptQuestion.display_position"
    )
    events: Mapped[list[BehaviorEvent]] = relationship(back_populates="attempt")
    features: Mapped[Optional[AttemptFeature]] = relationship(back_populates="attempt", uselist=False)
    ml_result: Mapped[Optional[MlAttemptResult]] = relationship(back_populates="attempt", uselist=False)
    review: Mapped[Optional[ManualReview]] = relationship(back_populates="attempt", uselist=False)
    behavioral_assessment: Mapped[Optional["BehavioralAssessment"]] = relationship(back_populates="attempt", uselist=False)


class AttemptQuestion(Base):
    __tablename__ = "attempt_questions"
    __table_args__ = (
        UniqueConstraint("attempt_id", "display_position", name="uq_attempt_q_pos"),
        UniqueConstraint("attempt_id", "exam_question_id", name="uq_attempt_exam_q"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), nullable=False, index=True)
    exam_question_id: Mapped[str] = mapped_column(ForeignKey("exam_questions.id"), nullable=False)
    public_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_position: Mapped[int] = mapped_column(Integer, nullable=False)
    marked_for_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    attempt: Mapped[ExamAttempt] = relationship(back_populates="questions")
    exam_question: Mapped[ExamQuestion] = relationship()
    options: Mapped[list[AttemptOption]] = relationship(
        back_populates="attempt_question", cascade="all, delete-orphan", order_by="AttemptOption.display_position"
    )
    answer: Mapped[Optional[AttemptAnswer]] = relationship(back_populates="attempt_question", uselist=False)


class AttemptOption(Base):
    __tablename__ = "attempt_options"
    __table_args__ = (
        UniqueConstraint("attempt_question_id", "display_position", name="uq_attempt_opt_pos"),
        UniqueConstraint("attempt_question_id", "exam_question_option_id", name="uq_attempt_exam_opt"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_question_id: Mapped[str] = mapped_column(ForeignKey("attempt_questions.id"), nullable=False, index=True)
    exam_question_option_id: Mapped[str] = mapped_column(ForeignKey("exam_question_options.id"), nullable=False)
    public_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_position: Mapped[int] = mapped_column(Integer, nullable=False)

    attempt_question: Mapped[AttemptQuestion] = relationship(back_populates="options")
    exam_option: Mapped[ExamQuestionOption] = relationship()


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_question_id: Mapped[str] = mapped_column(
        ForeignKey("attempt_questions.id"), unique=True, nullable=False, index=True
    )
    chosen_exam_question_option_id: Mapped[str] = mapped_column(
        ForeignKey("exam_question_options.id"), nullable=False
    )
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    changed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    attempt_question: Mapped[AttemptQuestion] = relationship(back_populates="answer")
    chosen_option: Mapped[ExamQuestionOption] = relationship()


class BehaviorEvent(Base):
    __tablename__ = "behavior_events"
    __table_args__ = (UniqueConstraint("attempt_id", "client_event_id", name="uq_attempt_client_event"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), nullable=False, index=True)
    client_event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    attempt_question_id: Mapped[Optional[str]] = mapped_column(ForeignKey("attempt_questions.id"), nullable=True)
    client_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    client_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sanitized_metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    attempt: Mapped[ExamAttempt] = relationship(back_populates="events")


class AttemptFeature(Base):
    __tablename__ = "attempt_features"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), unique=True, nullable=False)
    feature_version: Mapped[str] = mapped_column(String(20), nullable=False)
    features_json: Mapped[str] = mapped_column(Text, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    attempt: Mapped[ExamAttempt] = relationship(back_populates="features")


class MlModelVersion(Base):
    __tablename__ = "ml_model_versions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    selected_classifier: Mapped[str] = mapped_column(String(10), nullable=False)
    dataset_description: Mapped[str] = mapped_column(Text, nullable=False)
    data_origin: Mapped[str] = mapped_column(String(40), nullable=False)
    feature_version: Mapped[str] = mapped_column(String(20), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    validation_metrics_json: Mapped[str] = mapped_column(Text, nullable=False)
    test_metrics_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version_label: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    artifact_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class MlAttemptResult(Base):
    __tablename__ = "ml_attempt_results"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), unique=True, nullable=False)
    model_version_id: Mapped[Optional[str]] = mapped_column(ForeignKey("ml_model_versions.id"), nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    review_flag: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    observed_reasons_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    scoring_status: Mapped[str] = mapped_column(String(30), default="NOT_TRAINED", nullable=False)
    evidence_quality: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inference_proba: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    classifier_name: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    threshold_used: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    explanation_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    model_version_label: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    attempt: Mapped[ExamAttempt] = relationship(back_populates="ml_result")
    model_version: Mapped[Optional[MlModelVersion]] = relationship()


class ManualReview(Base):
    __tablename__ = "manual_reviews"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), unique=True, nullable=False)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="PENDING", nullable=False)
    teacher_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    attempt: Mapped[ExamAttempt] = relationship(back_populates="review")
    teacher: Mapped[User] = relationship()
    history: Mapped[list["ReviewHistory"]] = relationship(back_populates="review", cascade="all, delete-orphan")


class ReviewHistory(Base):
    __tablename__ = "review_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), nullable=False, index=True)
    review_id: Mapped[Optional[str]] = mapped_column(ForeignKey("manual_reviews.id"), nullable=True)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    previous_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    new_status: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    review: Mapped[Optional[ManualReview]] = relationship(back_populates="history")
    teacher: Mapped[User] = relationship()


class IntegrityPolicy(Base):
    __tablename__ = "integrity_policies"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    rules_json: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    exam_id: Mapped[Optional[str]] = mapped_column(ForeignKey("exams.id"), nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BehavioralAssessment(Base):
    __tablename__ = "behavioral_assessments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), unique=True, nullable=False, index=True)
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False)
    metrics_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    alerts_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    attempt: Mapped[ExamAttempt] = relationship(back_populates="behavioral_assessment")


class ResultDownloadAudit(Base):
    __tablename__ = "result_download_audits"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    attempt_id: Mapped[str] = mapped_column(ForeignKey("exam_attempts.id"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    downloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)


class StudentImportBatch(Base):
    __tablename__ = "student_import_batches"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    enrolled_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    teacher: Mapped[User] = relationship()
    course: Mapped[Course] = relationship()


class AuditLog(Base):
    """High-level admin actions. Never store passwords, tokens, or connection strings."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    actor_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailOperation(Base):
    """Delivery tracking only. The message body and activation token are never stored here."""

    __tablename__ = "email_operations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_operation_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    public_detail: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ActionToken(Base):
    __tablename__ = "action_tokens"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
