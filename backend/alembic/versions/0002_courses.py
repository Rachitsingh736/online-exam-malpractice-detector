"""courses, enrollments, profiles

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-30
"""
from typing import Sequence, Union
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels = None
depends_on = None


def _id() -> str:
    return uuid.uuid4().hex


def upgrade() -> None:
    op.create_table(
        "courses",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("semester", sa.String(40), nullable=True),
        sa.Column("academic_year", sa.String(20), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("color", sa.String(16), nullable=False),
        sa.Column("icon", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_course_code"),
    )
    op.create_table(
        "teacher_course_memberships",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("course_id", sa.String(32), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("membership_role", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("course_id", "teacher_id", name="uq_course_teacher"),
    )
    op.create_table(
        "student_course_enrollments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("course_id", sa.String(32), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("student_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("course_id", "student_id", name="uq_course_student"),
    )
    op.create_table(
        "student_profiles",
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("enrollment_number", sa.String(40), nullable=True),
        sa.Column("batch", sa.String(40), nullable=True),
        sa.Column("semester", sa.String(40), nullable=True),
        sa.UniqueConstraint("enrollment_number", name="uq_enrollment_number"),
    )
    op.create_table(
        "result_download_audits",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False),
        sa.Column("student_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("downloaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
    )

    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("question_bank_questions") as batch:
        batch.add_column(sa.Column("course_id", sa.String(32), nullable=True))
    with op.batch_alter_table("exams") as batch:
        batch.add_column(sa.Column("course_id", sa.String(32), nullable=True))
    with op.batch_alter_table("attempt_questions") as batch:
        batch.add_column(sa.Column("marked_for_review", sa.Boolean(), nullable=False, server_default=sa.false()))

    bind = op.get_bind()
    now = datetime.now(timezone.utc)
    legacy_id = _id()
    bind.execute(
        sa.text(
            "INSERT INTO courses (id, code, title, description, semester, academic_year, status, color, icon, created_at) "
            "VALUES (:id, :code, :title, :description, :semester, :year, :status, :color, :icon, :created)"
        ),
        {
            "id": legacy_id,
            "code": "LEGACY",
            "title": "Migrated exams",
            "description": "Backfilled course for exams created before multi-course support.",
            "semester": "1",
            "year": "2026-2027",
            "status": "ACTIVE",
            "color": "#64748B",
            "icon": "archive",
            "created": now,
        },
    )
    bind.execute(sa.text("UPDATE exams SET course_id = :cid WHERE course_id IS NULL"), {"cid": legacy_id})
    bind.execute(sa.text("UPDATE question_bank_questions SET course_id = :cid WHERE course_id IS NULL"), {"cid": legacy_id})
    teachers = bind.execute(sa.text("SELECT DISTINCT teacher_id FROM exams")).fetchall()
    for (teacher_id,) in teachers:
        bind.execute(
            sa.text(
                "INSERT INTO teacher_course_memberships (id, course_id, teacher_id, membership_role, status, created_at) "
                "VALUES (:id, :cid, :tid, :role, :status, :created)"
            ),
            {"id": _id(), "cid": legacy_id, "tid": teacher_id, "role": "LEAD", "status": "ACTIVE", "created": now},
        )
    assigned = bind.execute(sa.text("SELECT DISTINCT exam_assignments.student_id FROM exam_assignments")).fetchall()
    for (student_id,) in assigned:
        bind.execute(
            sa.text(
                "INSERT INTO student_course_enrollments (id, course_id, student_id, status, enrolled_at) "
                "VALUES (:id, :cid, :sid, :status, :enrolled)"
            ),
            {"id": _id(), "cid": legacy_id, "sid": student_id, "status": "ACTIVE", "enrolled": now},
        )
        bind.execute(
            sa.text(
                "INSERT OR IGNORE INTO student_profiles (user_id, enrollment_number, batch, semester) "
                "VALUES (:uid, :enr, :batch, :sem)"
            ),
            {"uid": student_id, "enr": None, "batch": "MCA-1", "sem": "1"},
        )


def downgrade() -> None:
    with op.batch_alter_table("attempt_questions") as batch:
        batch.drop_column("marked_for_review")
    with op.batch_alter_table("exams") as batch:
        batch.drop_column("course_id")
    with op.batch_alter_table("question_bank_questions") as batch:
        batch.drop_column("course_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("must_change_password")
    op.drop_table("result_download_audits")
    op.drop_table("student_profiles")
    op.drop_table("student_course_enrollments")
    op.drop_table("teacher_course_memberships")
    op.drop_table("courses")
