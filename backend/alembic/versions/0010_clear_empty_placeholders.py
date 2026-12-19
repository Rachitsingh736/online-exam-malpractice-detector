"""Drop migration placeholders from an installation that has no accounts.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-10

Earlier revisions insert a LEGACY subject and a General department so an
upgrade of an existing database can keep old exams. An installation with
no users, questions, exams, or enrollments does not need those rows.

A database that already has any of those records is left unchanged.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, Sequence[str], None] = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    occupied = 0
    for table in ("users", "exams", "question_bank_questions", "student_course_enrollments", "exam_attempts"):
        occupied += connection.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0
    if occupied:
        return
    for table in (
        "teacher_offering_assignments",
        "course_offerings",
        "teacher_course_memberships",
        "semester_levels",
        "academic_terms",
        "academic_years",
        "section_groups",
        "admission_batches",
        "programs",
        "departments",
        "courses",
    ):
        connection.execute(sa.text(f"DELETE FROM {table}"))


def downgrade() -> None:
    pass
