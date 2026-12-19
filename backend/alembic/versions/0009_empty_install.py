"""Remove placeholder academic rows from an empty installation.

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-10

Revision 0007 inserts a General department and a Current year so older
databases have a place to attach existing courses. A database with no
users and no subjects does not need those placeholders.

If any user or subject already exists, this revision changes nothing.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    users = connection.execute(sa.text("SELECT COUNT(*) FROM users")).scalar() or 0
    subjects = connection.execute(sa.text("SELECT COUNT(*) FROM courses")).scalar() or 0
    if users or subjects:
        return
    for table in (
        "teacher_offering_assignments",
        "course_offerings",
        "semester_levels",
        "academic_terms",
        "academic_years",
        "section_groups",
        "admission_batches",
        "programs",
        "departments",
    ):
        connection.execute(sa.text(f"DELETE FROM {table}"))


def downgrade() -> None:
    pass
