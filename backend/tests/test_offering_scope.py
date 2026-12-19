from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.entities import StudentCourseEnrollment, User
from app.models.enums import EnrollmentStatus
from tests.conftest import login
from tests.test_admin_assignment import _admin, _csrf
from tests.test_upgrade import make_course


def _structure(client: TestClient, course_id: str) -> tuple[str, str]:
    program = client.post("/api/admin/programs", json={"name": "Master of Computer Applications", "code": "MCA"}, headers=_csrf(client))
    year = client.post("/api/admin/academic-years", json={"label": "2026-2027"}, headers=_csrf(client))
    client.post("/api/admin/departments", json={"name": "Computer Science", "code": "CSE"}, headers=_csrf(client))
    semester = client.post(
        "/api/admin/semesters",
        json={"program_id": program.json()["id"], "name": "Semester 1", "sequence": 1},
        headers=_csrf(client),
    )
    section_a = client.post("/api/admin/sections", json={"name": "A"}, headers=_csrf(client))
    section_b = client.post("/api/admin/sections", json={"name": "B"}, headers=_csrf(client))
    assert semester.status_code == 200, semester.text
    common = {
        "course_id": course_id,
        "program_id": program.json()["id"],
        "academic_year_id": year.json()["id"],
        "semester_id": semester.json()["id"],
    }
    offering_a = client.post("/api/admin/offerings", json={**common, "section_id": section_a.json()["id"]}, headers=_csrf(client))
    offering_b = client.post("/api/admin/offerings", json={**common, "section_id": section_b.json()["id"]}, headers=_csrf(client))
    assert offering_a.status_code == 200, offering_a.text
    assert offering_b.status_code == 200, offering_b.text
    return offering_a.json()["id"], offering_b.json()["id"]


def test_teacher_of_section_a_cannot_see_section_b(client: TestClient, db: Session, teacher, student_b):
    admin = _admin(db)
    course = make_course(db, teacher, "ML")
    other = User(full_name="Section B Teacher", email="sectionb@example.com", password_hash=hash_password("Password123!"), role="TEACHER", is_active=True)
    db.add(other)
    db.commit()
    login(client, admin.email)
    offering_a, offering_b = _structure(client, course.id)
    assert client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client)).status_code == 200
    assert client.post(f"/api/admin/offerings/{offering_b}/teachers/{other.id}", headers=_csrf(client)).status_code == 200
    db.add(StudentCourseEnrollment(course_id=course.id, student_id=student_b.id, offering_id=offering_b, status=EnrollmentStatus.ACTIVE.value))
    db.commit()

    login(client, teacher.email)
    roster = client.get("/api/teacher/students")
    assert roster.status_code == 200
    assert student_b.email not in {row["email"] for row in roster.json()}
    denied = client.get(f"/api/teacher/offerings/{offering_b}/students")
    assert denied.status_code == 403
    created = client.post(
        "/api/teacher/students",
        json={"full_name": "Section A Student", "email": "sectiona@example.com", "offering_ids": [offering_a]},
        headers=_csrf(client),
    )
    assert created.status_code == 200, created.text
    visible = client.get("/api/teacher/students")
    assert "sectiona@example.com" in {row["email"] for row in visible.json()}
    assert visible.json()[0]["enrollments"][0]["section"] == "A"
    blocked = client.post(
        "/api/teacher/students",
        json={"full_name": "Wrong Section", "email": "wrong@example.com", "offering_ids": [offering_b]},
        headers=_csrf(client),
    )
    assert blocked.status_code == 403

    login(client, other.email)
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Section B quiz", "duration_minutes": 15, "course_id": course.id, "offering_id": offering_b, "question_ids": []},
        headers=_csrf(client),
    )
    assert exam.status_code == 200, exam.text
    login(client, teacher.email)
    hidden_exam = client.get(f"/api/teacher/exams/{exam.json()['id']}")
    assert hidden_exam.status_code == 404


def test_same_student_can_join_two_offerings_of_one_subject(client: TestClient, db: Session, teacher):
    admin = _admin(db)
    course = make_course(db, teacher, "DB")
    login(client, admin.email)
    offering_a, offering_b = _structure(client, course.id)
    client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client))
    client.post(f"/api/admin/offerings/{offering_b}/teachers/{teacher.id}", headers=_csrf(client))
    login(client, teacher.email)
    created = client.post(
        "/api/teacher/students",
        json={"full_name": "Both Sections", "email": "both@example.com", "offering_ids": [offering_a, offering_b]},
        headers=_csrf(client),
    )
    assert created.status_code == 200, created.text
    rows = db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.course_id == course.id).all()
    assert len(rows) == 2
    assert {row.offering_id for row in rows} == {offering_a, offering_b}


def test_subject_code_is_unique_ignoring_case_and_csv_import_rejects_a_blank_answer(client: TestClient, db: Session, teacher):
    admin = _admin(db)
    login(client, admin.email)
    first = client.post("/api/teacher/courses", json={"code": "mca401", "title": "Machine Learning"}, headers=_csrf(client))
    assert first.status_code == 200, first.text
    second = client.post("/api/teacher/courses", json={"code": "MCA401", "title": "Duplicate"}, headers=_csrf(client))
    assert second.status_code == 409
    course = make_course(db, teacher, "QA")
    login(client, teacher.email)
    preview = client.post(
        "/api/teacher/questions/import/csv/preview",
        data={"course_id": course.id},
        files={"file": ("questions.csv", b"text,option_a,option_b,option_c,option_d,answer\nWhat?,One,Two,Three,Four,\n", "text/csv")},
        headers=_csrf(client),
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["questions"][0]["valid"] is False
    assert preview.json()["questions"][0]["answer"] == ""
