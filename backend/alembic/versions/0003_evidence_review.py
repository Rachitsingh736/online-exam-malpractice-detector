"""evidence quality columns and review history

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-31
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ml_attempt_results") as batch:
        batch.add_column(sa.Column("evidence_quality", sa.String(20), nullable=True))
        batch.add_column(sa.Column("evidence_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("inference_proba", sa.Float(), nullable=True))
        batch.add_column(sa.Column("classifier_name", sa.String(10), nullable=True))
        batch.add_column(sa.Column("threshold_used", sa.Float(), nullable=True))
        batch.add_column(sa.Column("explanation_json", sa.Text(), nullable=True))
    op.create_table(
        "review_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False),
        sa.Column("review_id", sa.String(32), sa.ForeignKey("manual_reviews.id"), nullable=True),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("previous_status", sa.String(40), nullable=True),
        sa.Column("new_status", sa.String(40), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("review_history")
    with op.batch_alter_table("ml_attempt_results") as batch:
        batch.drop_column("explanation_json")
        batch.drop_column("threshold_used")
        batch.drop_column("classifier_name")
        batch.drop_column("inference_proba")
        batch.drop_column("evidence_json")
        batch.drop_column("evidence_quality")
