"""academic structure and course offerings

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-10

Existing courses, enrollments, exams, and teacher memberships are kept.
Each current course receives one offering so historical rows can point at it.
"""
from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels = None
depends_on = None


def _id() -> str:
    return uuid.uuid4().hex


def upgrade() -> None:
    now = datetime.now(timezone.utc)
    op.create_table(
        "institutions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("contact_email", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_institution_code"),
    )
    op.create_table(
        "departments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("institution_id", sa.String(32), sa.ForeignKey("institutions.id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("institution_id", "code", name="uq_department_code"),
    )
    op.create_table(
        "programs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("institution_id", sa.String(32), sa.ForeignKey("institutions.id"), nullable=False),
        sa.Column("department_id", sa.String(32), sa.ForeignKey("departments.id"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("institution_id", "code", name="uq_program_code"),
    )
    op.create_table(
        "academic_years",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("institution_id", sa.String(32), sa.ForeignKey("institutions.id"), nullable=False),
        sa.Column("label", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("institution_id", "label", name="uq_academic_year_label"),
    )
    op.create_table(
        "academic_terms",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("academic_year_id", sa.String(32), sa.ForeignKey("academic_years.id"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("academic_year_id", "name", name="uq_term_name"),
    )
    op.create_table(
        "semester_levels",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("program_id", sa.String(32), sa.ForeignKey("programs.id"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("program_id", "name", name="uq_semester_name"),
    )
    op.create_table(
        "section_groups",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("institution_id", sa.String(32), sa.ForeignKey("institutions.id"), nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("institution_id", "name", name="uq_section_name"),
    )
    op.create_table(
        "admission_batches",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("institution_id", sa.String(32), sa.ForeignKey("institutions.id"), nullable=False),
        sa.Column("label", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("institution_id", "label", name="uq_batch_label"),
    )
    op.create_table(
        "course_offerings",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("course_id", sa.String(32), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("program_id", sa.String(32), sa.ForeignKey("programs.id"), nullable=False),
        sa.Column("academic_year_id", sa.String(32), sa.ForeignKey("academic_years.id"), nullable=False),
        sa.Column("term_id", sa.String(32), sa.ForeignKey("academic_terms.id"), nullable=True),
        sa.Column("semester_id", sa.String(32), sa.ForeignKey("semester_levels.id"), nullable=True),
        sa.Column("section_id", sa.String(32), sa.ForeignKey("section_groups.id"), nullable=True),
        sa.Column("batch_id", sa.String(32), sa.ForeignKey("admission_batches.id"), nullable=True),
        sa.Column("offering_key", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("offering_key", name="uq_offering_key"),
    )
    op.create_table(
        "teacher_offering_assignments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("offering_id", sa.String(32), sa.ForeignKey("course_offerings.id"), nullable=False),
        sa.Column("teacher_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("offering_id", "teacher_id", name="uq_offering_teacher"),
    )
    op.add_column("student_course_enrollments", sa.Column("offering_id", sa.String(32), nullable=True))
    op.add_column("exams", sa.Column("offering_id", sa.String(32), nullable=True))
    op.create_index("ix_enrollment_offering", "student_course_enrollments", ["offering_id"])
    op.create_index("ix_exam_offering", "exams", ["offering_id"])

    bind = op.get_bind()
    institution_id = _id()
    department_id = _id()
    program_id = _id()
    year_id = _id()
    term_id = _id()
    section_id = _id()
    batch_id = _id()
    bind.execute(
        sa.text(
            "INSERT INTO institutions (id, name, code, contact_email, created_at, updated_at) "
            "VALUES (:id, :name, :code, NULL, :now, :now)"
        ),
        {"id": institution_id, "name": "Institution", "code": "MAIN", "now": now},
    )
    bind.execute(
        sa.text(
            "INSERT INTO departments (id, institution_id, name, code, status, created_at, updated_at) "
            "VALUES (:id, :institution_id, :name, :code, 'ACTIVE', :now, :now)"
        ),
        {"id": department_id, "institution_id": institution_id, "name": "General", "code": "GEN", "now": now},
    )
    bind.execute(
        sa.text(
            "INSERT INTO programs (id, institution_id, department_id, name, code, status, created_at, updated_at) "
            "VALUES (:id, :institution_id, :department_id, :name, :code, 'ACTIVE', :now, :now)"
        ),
        {
            "id": program_id,
            "institution_id": institution_id,
            "department_id": department_id,
            "name": "General",
            "code": "GEN",
            "now": now,
        },
    )
    bind.execute(
        sa.text(
            "INSERT INTO academic_years (id, institution_id, label, status, created_at) VALUES (:id, :institution_id, :label, 'ACTIVE', :now)"
        ),
        {"id": year_id, "institution_id": institution_id, "label": "Current", "now": now},
    )
    bind.execute(
        sa.text(
            "INSERT INTO academic_terms (id, academic_year_id, name, status, created_at) VALUES (:id, :year_id, :name, 'ACTIVE', :now)"
        ),
        {"id": term_id, "year_id": year_id, "name": "Current term", "now": now},
    )
    bind.execute(
        sa.text(
            "INSERT INTO section_groups (id, institution_id, name, status, created_at) VALUES (:id, :institution_id, :name, 'ACTIVE', :now)"
        ),
        {"id": section_id, "institution_id": institution_id, "name": "A", "now": now},
    )
    bind.execute(
        sa.text(
            "INSERT INTO admission_batches (id, institution_id, label, status, created_at) VALUES (:id, :institution_id, :label, 'ACTIVE', :now)"
        ),
        {"id": batch_id, "institution_id": institution_id, "label": "Current", "now": now},
    )
    semesters: dict[str, str] = {}
    courses = bind.execute(sa.text("SELECT id, semester FROM courses")).mappings().all()
    for course in courses:
        semester_name = (course["semester"] or "Unspecified").strip() or "Unspecified"
        semester_id = semesters.get(semester_name)
        if semester_id is None:
            semester_id = _id()
            semesters[semester_name] = semester_id
            bind.execute(
                sa.text(
                    "INSERT INTO semester_levels (id, program_id, name, sequence, status, created_at) "
                    "VALUES (:id, :program_id, :name, :sequence, 'ACTIVE', :now)"
                ),
                {
                    "id": semester_id,
                    "program_id": program_id,
                    "name": semester_name,
                    "sequence": len(semesters),
                    "now": now,
                },
            )
        offering_id = _id()
        key = "|".join([course["id"], program_id, year_id, term_id, semester_id, section_id, batch_id])
        bind.execute(
            sa.text(
                "INSERT INTO course_offerings (id, course_id, program_id, academic_year_id, term_id, semester_id, "
                "section_id, batch_id, offering_key, status, created_at, updated_at) "
                "VALUES (:id, :course_id, :program_id, :year_id, :term_id, :semester_id, :section_id, :batch_id, :key, 'ACTIVE', :now, :now)"
            ),
            {
                "id": offering_id,
                "course_id": course["id"],
                "program_id": program_id,
                "year_id": year_id,
                "term_id": term_id,
                "semester_id": semester_id,
                "section_id": section_id,
                "batch_id": batch_id,
                "key": key,
                "now": now,
            },
        )
        bind.execute(
            sa.text("UPDATE student_course_enrollments SET offering_id = :offering_id WHERE course_id = :course_id"),
            {"offering_id": offering_id, "course_id": course["id"]},
        )
        bind.execute(
            sa.text("UPDATE exams SET offering_id = :offering_id WHERE course_id = :course_id"),
            {"offering_id": offering_id, "course_id": course["id"]},
        )
        memberships = bind.execute(
            sa.text(
                "SELECT teacher_id FROM teacher_course_memberships WHERE course_id = :course_id AND status = 'ACTIVE'"
            ),
            {"course_id": course["id"]},
        ).mappings().all()
        for membership in memberships:
            bind.execute(
                sa.text(
                    "INSERT INTO teacher_offering_assignments (id, offering_id, teacher_id, status, created_at) "
                    "VALUES (:id, :offering_id, :teacher_id, 'ACTIVE', :now)"
                ),
                {"id": _id(), "offering_id": offering_id, "teacher_id": membership["teacher_id"], "now": now},
            )


def downgrade() -> None:
    op.drop_index("ix_exam_offering", table_name="exams")
    op.drop_index("ix_enrollment_offering", table_name="student_course_enrollments")
    op.drop_column("exams", "offering_id")
    op.drop_column("student_course_enrollments", "offering_id")
    op.drop_table("teacher_offering_assignments")
    op.drop_table("course_offerings")
    op.drop_table("admission_batches")
    op.drop_table("section_groups")
    op.drop_table("semester_levels")
    op.drop_table("academic_terms")
    op.drop_table("academic_years")
    op.drop_table("programs")
    op.drop_table("departments")
    op.drop_table("institutions")
