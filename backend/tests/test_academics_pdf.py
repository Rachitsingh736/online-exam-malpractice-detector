import io

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.entities import CourseOffering, QuestionBankQuestion, User
from app.services.pdf_questions import parse_question_text
from tests.conftest import login
from tests.test_admin_assignment import _admin, _csrf
from tests.test_upgrade import make_course


SAMPLE = """
Question 1: What is a primary key?
A. A unique row identifier
B. A backup file
C. A network port
D. A font name
Answer: A

2. Which statement is true?
A. SQL stores tables
B. SQL is a keyboard
C. SQL is a monitor
D. SQL is a cable
Answer: B
"""


def test_parser_does_not_guess_a_missing_answer():
    parsed = parse_question_text("1. What is a tuple?\nA. A row\nB. A column\nC. A file\nD. A disk\n")
    assert parsed[0]["valid"] is False
    assert parsed[0]["answer"] is None
    assert any("not guessed" in warning for warning in parsed[0]["warnings"])


def test_parser_reads_answer_keys():
    parsed = parse_question_text(SAMPLE)
    assert [item["answer"] for item in parsed] == ["A", "B"]
    assert all(item["valid"] for item in parsed)


def _pdf(text: str) -> bytes:
    buffer = io.BytesIO()
    document = canvas.Canvas(buffer)
    y = 800
    for line in text.splitlines():
        document.drawString(40, y, line[:110])
        y -= 16
    document.save()
    return buffer.getvalue()


def test_pdf_preview_does_not_save_and_confirm_is_idempotent(client: TestClient, db: Session, teacher):
    course = make_course(db, teacher, "OS")
    login(client, teacher.email)
    preview = client.post(
        "/api/teacher/questions/import/pdf/preview",
        data={"course_id": course.id},
        files={"file": ("questions.pdf", _pdf(SAMPLE), "application/pdf")},
        headers=_csrf(client),
    )
    assert preview.status_code == 200, preview.text
    assert db.query(QuestionBankQuestion).count() == 0
    body = preview.json()
    assert body["count"] == 2
    first = client.post(
        "/api/teacher/questions/import/pdf/confirm",
        json={"course_id": course.id, "questions": body["questions"]},
        headers=_csrf(client),
    )
    assert first.status_code == 200, first.text
    assert first.json()["created"] == 2
    second = client.post(
        "/api/teacher/questions/import/pdf/confirm",
        json={"course_id": course.id, "questions": body["questions"]},
        headers=_csrf(client),
    )
    assert second.json()["created"] == 0
    assert second.json()["skipped"] == 2
    assert db.query(QuestionBankQuestion).filter(QuestionBankQuestion.course_id == course.id).count() == 2


def test_student_without_a_course_is_rejected(client: TestClient, db: Session, teacher):
    login(client, teacher.email)
    denied = client.post(
        "/api/teacher/students",
        json={"full_name": "No Course", "email": "nocourse@example.com", "course_ids": []},
        headers=_csrf(client),
    )
    assert denied.status_code == 400
    assert db.query(User).filter(User.email == "nocourse@example.com").count() == 0


def test_admin_can_create_program_and_offering(client: TestClient, db: Session, teacher):
    admin = _admin(db)
    course = make_course(db, teacher, "CN")
    login(client, admin.email)
    department = client.post("/api/admin/departments", json={"name": "Computer Science", "code": "CSE"}, headers=_csrf(client))
    assert department.status_code == 200, department.text
    program = client.post("/api/admin/programs", json={"name": "Master of Computer Applications", "code": "MCA"}, headers=_csrf(client))
    assert program.status_code == 200, program.text
    year = client.post("/api/admin/academic-years", json={"label": "2026-2027"}, headers=_csrf(client))
    section = client.post("/api/admin/sections", json={"name": "B"}, headers=_csrf(client))
    offering = client.post(
        "/api/admin/offerings",
        json={
            "course_id": course.id,
            "program_id": program.json()["id"],
            "academic_year_id": year.json()["id"],
            "section_id": section.json()["id"],
        },
        headers=_csrf(client),
    )
    assert offering.status_code == 200, offering.text
    duplicate = client.post(
        "/api/admin/offerings",
        json={
            "course_id": course.id,
            "program_id": program.json()["id"],
            "academic_year_id": year.json()["id"],
            "section_id": section.json()["id"],
        },
        headers=_csrf(client),
    )
    assert duplicate.status_code == 409
    assigned = client.post(
        f"/api/admin/offerings/{offering.json()['id']}/teachers/{teacher.id}",
        headers=_csrf(client),
    )
    assert assigned.status_code == 200, assigned.text
    assert db.query(CourseOffering).count() >= 1
    assert client.get("/api/admin/structure").status_code == 200
    summary = client.get("/api/admin/summary")
    assert summary.status_code == 200
    assert summary.json()["programs"] >= 1
    login(client, teacher.email)
    hidden = client.post("/api/admin/departments", json={"name": "Nope", "code": "NO"}, headers=_csrf(client))
    assert hidden.status_code == 403


def test_teacher_cannot_import_into_another_course(client: TestClient, db: Session, teacher):
    other = User(full_name="Other", email="other.teacher@example.com", password_hash="x", role="TEACHER", is_active=True)
    db.add(other)
    db.commit()
    course = make_course(db, other, "AI")
    login(client, teacher.email)
    denied = client.post(
        "/api/teacher/questions/import/pdf/preview",
        data={"course_id": course.id},
        files={"file": ("questions.pdf", _pdf(SAMPLE), "application/pdf")},
        headers=_csrf(client),
    )
    assert denied.status_code == 403
