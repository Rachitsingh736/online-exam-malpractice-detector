"""student import history

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-02
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "student_import_batches",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("course_id", sa.String(32), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enrolled_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("student_import_batches")
