"""Migrate a disposable database and walk through the first-admin presentation path.

Prints counts and step names only. Does not print passwords, emails, or tokens.
"""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BACKEND = Path(__file__).resolve().parents[1]
FRESH = Path(os.environ["FRESH_DB"]).resolve()
PRESERVED = Path(os.environ["PRESERVED_DB"]).resolve()
PASSWORD = "FreshCheck9a"
if FRESH.exists() or FRESH == PRESERVED:
    raise SystemExit("Fresh install test needs a separate new database.")
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + FRESH.as_posix()
os.environ["SECRET_KEY"] = "fresh-check-secret"
os.environ["EMAIL_PROVIDER"] = "test"
os.environ["AZURE_COMMUNICATION_CONNECTION_STRING"] = ""
os.environ["AZURE_EMAIL_SENDER"] = ""
os.environ["FRONTEND_BASE_URL"] = "http://127.0.0.1:5173"
os.environ["ML_ALLOW_DISK_ARTIFACTS"] = "0"
os.environ["ARTIFACTS_DIR"] = str(FRESH.parent / "artifacts")

TABLES = {
    "users": "SELECT role, COUNT(*) FROM users GROUP BY role",
    "courses": "SELECT COUNT(*) FROM courses",
    "course_offerings": "SELECT COUNT(*) FROM course_offerings",
    "student_course_enrollments": "SELECT COUNT(*) FROM student_course_enrollments",
    "question_bank_questions": "SELECT COUNT(*) FROM question_bank_questions",
    "exams": "SELECT COUNT(*) FROM exams",
    "exam_attempts": "SELECT COUNT(*) FROM exam_attempts",
    "manual_reviews": "SELECT COUNT(*) FROM manual_reviews",
    "departments": "SELECT COUNT(*) FROM departments",
}


def fail(message: str) -> None:
    print(message)
    raise SystemExit(1)


def counts(path: Path) -> dict:
    if not path.exists():
        return {}
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    found = {}
    for name, sql in TABLES.items():
        try:
            found[name] = connection.execute(sql).fetchall()
        except sqlite3.OperationalError:
            found[name] = None
    version = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    connection.close()
    found["alembic"] = version[0] if version else None
    return found


def redact(text: str) -> str:
    return re.sub(r"(token=)[^&\s\"]+", r"\1redacted", text)[:400]


def main() -> None:
    before = counts(PRESERVED)
    migrated = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )
    if migrated.returncode != 0:
        fail(migrated.stderr[-500:])
    fresh = counts(FRESH)
    if fresh.get("alembic") != "0013":
        fail(f"fresh revision {fresh.get('alembic')}")
    for name in ("courses", "course_offerings", "student_course_enrollments", "question_bank_questions", "exams", "exam_attempts", "manual_reviews", "departments"):
        if fresh[name] != [(0,)]:
            fail(f"{name} is not empty: {fresh[name]}")
    if fresh["users"] != []:
        fail(f"users are not empty: {fresh['users']}")

    bare = os.environ.copy()
    for key in ("ADMIN_NAME", "ADMIN_EMAIL", "ADMIN_PASSWORD", "ADMIN_PASSWORD_CONFIRM"):
        bare.pop(key, None)
    refused = subprocess.run([sys.executable, "-m", "app.scripts.bootstrap_admin"], cwd=BACKEND, env=bare, capture_output=True, text=True)
    if refused.returncode != 2:
        fail(f"bootstrap without input returned {refused.returncode}")

    created = bare.copy()
    created.update({"ADMIN_NAME": "Presentation Admin", "ADMIN_EMAIL": "presentation.admin@example.com", "ADMIN_PASSWORD": PASSWORD})
    first = subprocess.run([sys.executable, "-m", "app.scripts.bootstrap_admin"], cwd=BACKEND, env=created, capture_output=True, text=True)
    if first.returncode != 0 or "Created administrator" not in first.stdout:
        fail("bootstrap did not create the administrator")
    hashed = sqlite3.connect(FRESH).execute("SELECT password_hash FROM users").fetchone()[0]
    second = subprocess.run([sys.executable, "-m", "app.scripts.bootstrap_admin"], cwd=BACKEND, env=created, capture_output=True, text=True)
    if second.returncode != 0 or "already exists" not in second.stdout:
        fail("second bootstrap did not refuse")
    hashed_again = sqlite3.connect(FRESH).execute("SELECT password_hash FROM users").fetchone()[0]
    if hashed != hashed_again:
        fail("second bootstrap changed the password hash")
    roles = sqlite3.connect(FRESH).execute("SELECT role, COUNT(*) FROM users GROUP BY role").fetchall()
    if roles != [("ADMIN", 1)]:
        fail(f"unexpected roles {roles}")

    sys.path.insert(0, str(BACKEND))
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)

    def headers() -> dict:
        client.get("/api/auth/csrf")
        return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}

    def login(email: str, password: str):
        return client.post("/api/auth/login", json={"email": email, "password": password}, headers=headers())

    stale = client.get("/api/auth/me", cookies={"exam_session": "stale-session-token"})
    if stale.status_code != 401:
        fail(f"stale session returned {stale.status_code}")
    signed = login("presentation.admin@example.com", PASSWORD)
    if signed.status_code != 200 or signed.json().get("role") != "ADMIN":
        fail("new administrator could not sign in")
    if PRESERVED.exists():
        old_admin = sqlite3.connect(f"file:{PRESERVED}?mode=ro", uri=True).execute(
            "SELECT email FROM users WHERE role = 'ADMIN' LIMIT 1"
        ).fetchone()
        if old_admin is not None:
            rejected = login(old_admin[0], PASSWORD)
            if rejected.status_code == 200:
                fail("preserved administrator authenticated against the fresh database")
            client.cookies.clear()
            signed = login("presentation.admin@example.com", PASSWORD)
            if signed.status_code != 200:
                fail("new administrator could not sign in after the rejected attempt")

    def post(path: str, body: dict):
        response = client.post(path, json=body, headers=headers())
        if response.status_code >= 400:
            fail(f"{path} {response.status_code} {redact(response.text)}")
        return response.json()

    department = post("/api/admin/departments", {"name": "Computer Science", "code": "CSE"})
    program = post("/api/admin/programs", {"name": "Master of Computer Applications", "code": "MCA", "department_id": department["id"]})
    year = post("/api/admin/academic-years", {"label": "2026-2027"})
    semester = post("/api/admin/semesters", {"program_id": program["id"], "name": "Semester 1", "sequence": 1})
    section = post("/api/admin/sections", {"name": "A"})
    subject = post("/api/teacher/courses", {"code": "mca401", "title": "Machine Learning", "department_id": department["id"], "credits": 4})
    offering = post(
        "/api/admin/offerings",
        {
            "course_id": subject["id"],
            "program_id": program["id"],
            "academic_year_id": year["id"],
            "semester_id": semester["id"],
            "section_id": section["id"],
        },
    )
    invited = client.post(
        "/api/admin/teachers",
        data={"full_name": "Section Teacher", "email": "section.teacher@example.com"},
        headers=headers(),
    )
    if invited.status_code != 200 or not invited.json().get("activation_path"):
        fail(f"teacher invite {invited.status_code}")
    teacher_token = parse_qs(urlparse(invited.json()["activation_path"]).query)["token"][0]
    teacher_id = invited.json()["id"]
    activated = client.post("/api/auth/activate", json={"token": teacher_token, "new_password": "TeacherPass1"})
    if activated.status_code != 200:
        fail(f"teacher activation {activated.status_code}")
    assigned = client.post(f"/api/admin/offerings/{offering['id']}/teachers/{teacher_id}", headers=headers())
    if assigned.status_code != 200:
        fail(f"assignment {assigned.status_code} {redact(assigned.text)}")
    if login("section.teacher@example.com", "TeacherPass1").status_code != 200:
        fail("teacher login failed")
    student = post(
        "/api/teacher/students",
        {"full_name": "Section Student", "email": "section.student@example.com", "offering_ids": [offering["id"]]},
    )
    roster = client.get("/api/teacher/students")
    if "section.student@example.com" not in {row["email"] for row in roster.json()}:
        fail("student was not on the offering roster")
    student_token = parse_qs(urlparse(student["activation_path"]).query)["token"][0]
    if client.post("/api/auth/activate", json={"token": student_token, "new_password": "StudentPass1"}).status_code != 200:
        fail("student activation failed")
    question = post(
        "/api/teacher/questions",
        {
            "text": "What is 2 + 2?",
            "topic": "Arithmetic",
            "difficulty": "Easy",
            "marks": 1,
            "course_id": subject["id"],
            "options": [
                {"text": "3", "is_correct": False},
                {"text": "4", "is_correct": True},
                {"text": "5", "is_correct": False},
                {"text": "6", "is_correct": False},
            ],
        },
    )
    exam = post(
        "/api/teacher/exams",
        {
            "title": "Presentation quiz",
            "duration_minutes": 20,
            "course_id": subject["id"],
            "offering_id": offering["id"],
            "question_ids": [question["id"]],
        },
    )
    client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student["student"]["id"]]}, headers=headers())
    published = client.post(f"/api/teacher/exams/{exam['id']}/publish", headers=headers())
    if published.status_code != 200:
        fail(f"publish {published.status_code} {redact(published.text)}")
    if login("section.student@example.com", "StudentPass1").status_code != 200:
        fail("student login failed")
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=headers())
    if started.status_code != 200 or started.json().get("status") != "IN_PROGRESS":
        fail(f"start {started.status_code} {redact(started.text)}")
    if started.json().get("remaining_seconds", 0) < 19 * 60:
        fail("exam timer was already exhausted")
    submitted = client.post(
        f"/api/student/attempts/{started.json()['attempt_ref']}/submit",
        json={"events": []},
        headers=headers(),
    )
    if submitted.status_code != 200 or submitted.json().get("status") != "SUBMITTED":
        fail(f"submit {submitted.status_code} {redact(submitted.text)}")
    if login("section.teacher@example.com", "TeacherPass1").status_code != 200:
        fail("teacher could not return")
    results = client.get(f"/api/teacher/exams/{exam['id']}/results")
    if results.status_code != 200 or results.json()["attempts"][0]["status"] != "SUBMITTED":
        fail("teacher could not see the submission")
    detail = client.get(f"/api/teacher/attempts/{results.json()['attempts'][0]['attempt_id']}")
    if detail.status_code != 200 or "tab_away" not in detail.json():
        fail(f"integrity view {detail.status_code}")
    released = client.post(f"/api/teacher/exams/{exam['id']}/release-results", headers=headers())
    if released.status_code != 200:
        fail(f"release {released.status_code}")
    if login("section.student@example.com", "StudentPass1").status_code != 200:
        fail("student could not return for the result")
    result = client.get(f"/api/student/attempts/{started.json()['attempt_ref']}/result")
    if result.status_code != 200 or result.json().get("results_released") is not True:
        fail(f"student result {result.status_code} {redact(result.text)}")
    after = counts(PRESERVED)
    if before != after:
        fail("preserved database counts changed")
    print("fresh install verified")
    print(f"revision {fresh['alembic']}")
    print("preserved database unchanged")


if __name__ == "__main__":
    main()
