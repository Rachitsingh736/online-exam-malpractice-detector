"""Exam assignment policy. Does not delete academic records.

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, Sequence[str], None] = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("exams") as batch:
        batch.add_column(sa.Column("assignment_policy", sa.String(length=20), nullable=False, server_default="SELECTED"))
    op.execute(
        sa.text(
            "UPDATE exams SET assignment_policy = 'ALL_ENROLLED' "
            "WHERE offering_id IS NOT NULL AND status IN ('PUBLISHED', 'CLOSED')"
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("exams") as batch:
        batch.drop_column("assignment_policy")
