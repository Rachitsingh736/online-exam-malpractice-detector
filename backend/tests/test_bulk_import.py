from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import login
from tests.test_upgrade import make_course


def _h(client: TestClient) -> dict:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}


def test_bulk_import_creates_and_enrolls_without_duplicate_accounts(client: TestClient, db, teacher, student_a):
    course = make_course(db, teacher, "DBMS")
    login(client, teacher.email)
    csv_body = (
        "full_name,email,enrollment_number,batch,semester\n"
        f"Student A,{student_a.email},ENRA,2026,3\n"
        "New Student,new.student@example.com,ENRB,2026,3\n"
    ).encode()
    preview = client.post(
        "/api/teacher/students/import/preview",
        data={"course_id": course.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_h(client),
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["existing_count"] == 1
    assert body["create_count"] == 1
    confirm = client.post(
        "/api/teacher/students/import/confirm",
        data={"course_id": course.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_h(client),
    )
    assert confirm.status_code == 200, confirm.text
    result = confirm.json()
    assert result["created"] == 1
    assert result["enrolled"] == 2
    roster = client.get(f"/api/teacher/courses/{course.id}/students").json()
    emails = {row["email"] for row in roster}
    assert student_a.email in emails
    assert "new.student@example.com" in emails
    history = client.get("/api/teacher/students/imports").json()
    assert history[0]["created_count"] == 1
