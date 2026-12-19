# Database migrations

Alembic and FastAPI both read the backend settings. The default SQLite file is `backend/exam_fresh.db`. A relative SQLite filename in `DATABASE_URL` resolves under `backend/`. An existing local override can select a different file.

Work on a copy if you need to preserve an existing database. Make a verified SQLite backup outside the repository before changing a populated database. A running database may have pending transactions in its WAL file.

```bash
cd backend
source .venv/bin/activate
alembic heads
alembic upgrade head
alembic current
```

The migration chain in this checkout ends at `0013`.

| Revision | Change |
| --- | --- |
| 0001 | Initial users, sessions, exam, grading and review schema |
| 0002 | Courses, memberships, enrollments and profiles |
| 0003 | Evidence quality and review history |
| 0004 | Student import history |
| 0005 | Account activation and reset tokens |
| 0006 | Email delivery operations |
| 0007 | Academic structure and course offerings |
| 0008 | Offering-level enrollment constraints, subject metadata and audit log |
| 0009 | Remove placeholder academic rows on an empty installation |
| 0010 | Clear remaining empty-install placeholders when no accounts exist |
| 0011 | Record enrollment actors |
| 0012 | Store exam assignment policy |
| 0013 | Store integrity policies, assessments and model version metadata |

Create the first administrator with `python -m app.scripts.bootstrap_admin` after migration. The [fresh installation test](backend/tests/test_fresh_install.py) exercises the initial schema and onboarding flow. Downgrades can remove data.
