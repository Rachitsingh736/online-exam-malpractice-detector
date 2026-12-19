"""Behavioral policy snapshots and assessments. Does not rewrite historical ML scores.

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, Sequence[str], None] = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integrity_policies",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("rules_json", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("exam_id", sa.String(length=32), sa.ForeignKey("exams.id"), nullable=True),
        sa.Column("created_by_id", sa.String(length=32), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "behavioral_assessments",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("attempt_id", sa.String(length=32), sa.ForeignKey("exam_attempts.id"), nullable=False),
        sa.Column("policy_version", sa.String(length=40), nullable=False),
        sa.Column("metrics_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("alerts_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_behavioral_assessments_attempt_id", "behavioral_assessments", ["attempt_id"], unique=True)
    with op.batch_alter_table("exams") as batch:
        batch.add_column(sa.Column("integrity_policy_snapshot_json", sa.Text(), nullable=True))
    with op.batch_alter_table("ml_model_versions") as batch:
        batch.add_column(sa.Column("version_label", sa.String(length=80), nullable=True))
        batch.add_column(sa.Column("artifact_hash", sa.String(length=64), nullable=True))
    with op.batch_alter_table("ml_attempt_results") as batch:
        batch.add_column(sa.Column("model_version_label", sa.String(length=80), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("ml_attempt_results") as batch:
        batch.drop_column("model_version_label")
    with op.batch_alter_table("ml_model_versions") as batch:
        batch.drop_column("artifact_hash")
        batch.drop_column("version_label")
    with op.batch_alter_table("exams") as batch:
        batch.drop_column("integrity_policy_snapshot_json")
    op.drop_index("ix_behavioral_assessments_attempt_id", table_name="behavioral_assessments")
    op.drop_table("behavioral_assessments")
    op.drop_table("integrity_policies")
