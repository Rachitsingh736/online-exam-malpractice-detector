"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-10-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("csrf_token", sa.String(128), nullable=False),
    )
    op.create_index("ix_auth_sessions_token_hash", "auth_sessions", ["token_hash"], unique=True)

    op.create_table(
        "question_bank_questions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(120), nullable=True),
        sa.Column("difficulty", sa.String(40), nullable=True),
        sa.Column("marks", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "question_bank_options",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("question_id", sa.String(32), sa.ForeignKey("question_bank_questions.id"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("original_position", sa.Integer(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("question_id", "original_position", name="uq_bank_option_pos"),
    )

    op.create_table(
        "exams",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("availability_start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("availability_end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("results_released", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "exam_questions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("exam_id", sa.String(32), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("source_question_id", sa.String(32), nullable=False),
        sa.Column("frozen_text", sa.Text(), nullable=False),
        sa.Column("frozen_marks", sa.Integer(), nullable=False),
        sa.Column("topic", sa.String(120), nullable=True),
        sa.Column("difficulty", sa.String(40), nullable=True),
        sa.Column("initial_author_order", sa.Integer(), nullable=False),
        sa.UniqueConstraint("exam_id", "source_question_id", name="uq_exam_source_question"),
    )

    op.create_table(
        "exam_question_options",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("exam_question_id", sa.String(32), sa.ForeignKey("exam_questions.id"), nullable=False),
        sa.Column("source_option_id", sa.String(32), nullable=False),
        sa.Column("frozen_text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("original_position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("exam_question_id", "source_option_id", name="uq_exam_source_option"),
    )

    op.create_table(
        "exam_assignments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("exam_id", sa.String(32), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("student_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("exam_id", "student_id", name="uq_exam_student"),
    )

    op.create_table(
        "exam_attempts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("exam_id", sa.String(32), sa.ForeignKey("exams.id"), nullable=False),
        sa.Column("student_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("public_ref", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_marks", sa.Integer(), nullable=True),
        sa.Column("obtained_marks", sa.Integer(), nullable=True),
        sa.Column("question_option_order_fingerprint", sa.Text(), nullable=False),
        sa.UniqueConstraint("exam_id", "student_id", name="uq_attempt_exam_student"),
        sa.UniqueConstraint("public_ref", name="uq_attempt_public_ref"),
    )

    op.create_table(
        "attempt_questions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False),
        sa.Column("exam_question_id", sa.String(32), sa.ForeignKey("exam_questions.id"), nullable=False),
        sa.Column("public_ref", sa.String(64), nullable=False),
        sa.Column("display_position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("attempt_id", "display_position", name="uq_attempt_q_pos"),
        sa.UniqueConstraint("attempt_id", "exam_question_id", name="uq_attempt_exam_q"),
        sa.UniqueConstraint("public_ref", name="uq_attempt_q_ref"),
    )

    op.create_table(
        "attempt_options",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_question_id", sa.String(32), sa.ForeignKey("attempt_questions.id"), nullable=False),
        sa.Column("exam_question_option_id", sa.String(32), sa.ForeignKey("exam_question_options.id"), nullable=False),
        sa.Column("public_ref", sa.String(64), nullable=False),
        sa.Column("display_position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("attempt_question_id", "display_position", name="uq_attempt_opt_pos"),
        sa.UniqueConstraint("attempt_question_id", "exam_question_option_id", name="uq_attempt_exam_opt"),
        sa.UniqueConstraint("public_ref", name="uq_attempt_opt_ref"),
    )

    op.create_table(
        "attempt_answers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_question_id", sa.String(32), sa.ForeignKey("attempt_questions.id"), nullable=False, unique=True),
        sa.Column("chosen_exam_question_option_id", sa.String(32), sa.ForeignKey("exam_question_options.id"), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_count", sa.Integer(), nullable=False),
    )

    op.create_table(
        "behavior_events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False),
        sa.Column("client_event_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("attempt_question_id", sa.String(32), sa.ForeignKey("attempt_questions.id"), nullable=True),
        sa.Column("client_seq", sa.Integer(), nullable=False),
        sa.Column("client_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sanitized_metadata_json", sa.Text(), nullable=True),
        sa.UniqueConstraint("attempt_id", "client_event_id", name="uq_attempt_client_event"),
    )

    op.create_table(
        "attempt_features",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False, unique=True),
        sa.Column("feature_version", sa.String(20), nullable=False),
        sa.Column("features_json", sa.Text(), nullable=False),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "ml_model_versions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("selected_classifier", sa.String(10), nullable=False),
        sa.Column("dataset_description", sa.Text(), nullable=False),
        sa.Column("data_origin", sa.String(40), nullable=False),
        sa.Column("feature_version", sa.String(20), nullable=False),
        sa.Column("artifact_path", sa.String(500), nullable=False),
        sa.Column("validation_metrics_json", sa.Text(), nullable=False),
        sa.Column("test_metrics_json", sa.Text(), nullable=True),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.create_table(
        "ml_attempt_results",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False, unique=True),
        sa.Column("model_version_id", sa.String(32), sa.ForeignKey("ml_model_versions.id"), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("review_flag", sa.Boolean(), nullable=True),
        sa.Column("observed_reasons_json", sa.Text(), nullable=True),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scoring_status", sa.String(30), nullable=False),
    )

    op.create_table(
        "manual_reviews",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("attempt_id", sa.String(32), sa.ForeignKey("exam_attempts.id"), nullable=False, unique=True),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("review_status", sa.String(40), nullable=False),
        sa.Column("teacher_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    for table in [
        "manual_reviews",
        "ml_attempt_results",
        "ml_model_versions",
        "attempt_features",
        "behavior_events",
        "attempt_answers",
        "attempt_options",
        "attempt_questions",
        "exam_attempts",
        "exam_assignments",
        "exam_question_options",
        "exam_questions",
        "exams",
        "question_bank_options",
        "question_bank_questions",
        "auth_sessions",
        "users",
    ]:
        op.drop_table(table)
