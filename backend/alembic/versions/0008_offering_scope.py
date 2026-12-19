"""offering-scoped enrollment uniqueness, subject metadata, audit log

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-10

Does not delete users, exams, attempts, questions, or enrollments.
Drops the subject-wide unique enrollment so two offerings of one subject
can enroll the same student. Legacy rows with no offering stay unique
per subject.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, Sequence[str], None] = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("courses", sa.Column("department_id", sa.String(32), nullable=True))
    op.add_column("courses", sa.Column("credits", sa.Integer(), nullable=True))
    op.create_index("ix_courses_department", "courses", ["department_id"])
    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.drop_constraint("uq_course_student", type_="unique")
    op.create_index(
        "uq_offering_student",
        "student_course_enrollments",
        ["offering_id", "student_id"],
        unique=True,
        sqlite_where=sa.text("offering_id IS NOT NULL"),
        postgresql_where=sa.text("offering_id IS NOT NULL"),
    )
    op.create_index(
        "uq_legacy_course_student",
        "student_course_enrollments",
        ["course_id", "student_id"],
        unique=True,
        sqlite_where=sa.text("offering_id IS NULL"),
        postgresql_where=sa.text("offering_id IS NULL"),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("actor_id", sa.String(32), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(32), nullable=True),
        sa.Column("summary", sa.String(300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_index("uq_legacy_course_student", table_name="student_course_enrollments")
    op.drop_index("uq_offering_student", table_name="student_course_enrollments")
    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.create_unique_constraint("uq_course_student", ["course_id", "student_id"])
    op.drop_index("ix_courses_department", table_name="courses")
    op.drop_column("courses", "credits")
    op.drop_column("courses", "department_id")
