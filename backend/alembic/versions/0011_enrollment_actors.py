"""Enrollment actor columns. Does not delete academic records.

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-10
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.add_column(sa.Column("enrolled_by_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("removed_by_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("removal_reason", sa.String(300), nullable=True))
    op.create_index("ix_enrollments_enrolled_by", "student_course_enrollments", ["enrolled_by_id"])
    op.create_index("ix_enrollments_removed_by", "student_course_enrollments", ["removed_by_id"])


def downgrade() -> None:
    op.drop_index("ix_enrollments_removed_by", table_name="student_course_enrollments")
    op.drop_index("ix_enrollments_enrolled_by", table_name="student_course_enrollments")
    with op.batch_alter_table("student_course_enrollments") as batch:
        batch.drop_column("removal_reason")
        batch.drop_column("removed_by_id")
        batch.drop_column("enrolled_by_id")
