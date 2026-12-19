from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.models.entities import Course, EmailOperation, StudentCourseEnrollment, TeacherCourseMembership, User
from app.models.enums import EnrollmentStatus, UserRole
from tests.conftest import login
from tests.test_questions_exams import valid_question
from tests.test_shuffle import publish_exam


def _h(client: TestClient) -> dict:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}


def make_course(db, teacher: User, code: str, student: User | None = None) -> Course:
    course = Course(code=code, title=code, status="ACTIVE", color="#5B5CE6", icon="book")
    db.add(course)
    db.commit()
    db.refresh(course)
    db.add(
        TeacherCourseMembership(
            course_id=course.id, teacher_id=teacher.id, membership_role="LEAD", status="ACTIVE"
        )
    )
    if student is not None:
        db.add(
            StudentCourseEnrollment(
                course_id=course.id, student_id=student.id, status=EnrollmentStatus.ACTIVE.value
            )
        )
    db.commit()
    return course


def test_teacher_isolation_and_shared_student(client: TestClient, db, teacher, student_a, student_b):
    teacher_b = User(
        full_name="Teacher B",
        email="teacherb@example.com",
        password_hash=hash_password("Password123!"),
        role=UserRole.TEACHER.value,
    )
    db.add(teacher_b)
    db.commit()
    db.refresh(teacher_b)
    course_a = make_course(db, teacher, "DBMS", student_a)
    make_course(db, teacher, "EXTRA", student_b)
    course_b = make_course(db, teacher_b, "JAVA", student_a)

    login(client, teacher.email)
    roster_a = client.get(f"/api/teacher/courses/{course_a.id}/students").json()
    assert {row["email"] for row in roster_a} == {student_a.email}

    other = client.get(f"/api/teacher/courses/{course_b.id}/students")
    assert other.status_code == 403

    login(client, teacher_b.email)
    directory = client.get("/api/teacher/students").json()
    emails = {row["email"] for row in directory}
    assert student_a.email in emails
    assert student_b.email not in emails


def test_enroll_existing_is_idempotent(client: TestClient, db, teacher, student_a):
    course = make_course(db, teacher, "ML")
    login(client, teacher.email)
    payload = {"email": student_a.email, "course_ids": [course.id]}
    first = client.post("/api/teacher/students/enroll-existing", json=payload, headers=_h(client))
    assert first.status_code == 200, first.text
    assert first.json()["enrolled"] == 1
    second = client.post("/api/teacher/students/enroll-existing", json=payload, headers=_h(client))
    assert second.status_code == 200
    assert second.json()["enrolled"] == 0
    assert second.json()["user_id"] == student_a.id
    roster = client.get(f"/api/teacher/courses/{course.id}/students").json()
    assert len(roster) == 1


def test_create_student_queues_activation_without_password(client: TestClient, db, teacher):
    course = make_course(db, teacher, "DS")
    login(client, teacher.email)
    created = client.post(
        "/api/teacher/students",
        json={
            "full_name": "New Student",
            "email": "new.student@example.com",
            "enrollment_number": "ENR-1001",
            "course_ids": [course.id],
        },
        headers=_h(client),
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert "temporary_password" not in body
    assert body["student"]["email"] == "new.student@example.com"
    assert body["student"]["is_active"] is False
    assert body["email"]["status"] == "ACCEPTED_FOR_DELIVERY"
    duplicate = client.post(
        "/api/teacher/students",
        json={"full_name": "Dup", "email": "new.student@example.com", "course_ids": [course.id]},
        headers=_h(client),
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["already_enrolled"] == 1
    assert duplicate.json()["created"] is False
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "new.student@example.com").count() == 1


def test_assign_requires_enrollment(client: TestClient, db, teacher, student_a, student_b):
    course = make_course(db, teacher, "JAVA", student_a)
    login(client, teacher.email)
    q = client.post("/api/teacher/questions", json=valid_question(course_id=course.id), headers=_h(client)).json()
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Java quiz", "duration_minutes": 10, "question_ids": [q["id"]], "course_id": course.id},
        headers=_h(client),
    ).json()
    blocked = client.post(
        f"/api/teacher/exams/{exam['id']}/assign",
        json={"student_ids": [student_b.id]},
        headers=_h(client),
    )
    assert blocked.status_code == 400
    ok = client.post(
        f"/api/teacher/exams/{exam['id']}/assign",
        json={"student_ids": [student_a.id]},
        headers=_h(client),
    )
    assert ok.status_code == 200, ok.text


def test_student_all_course_results_and_pdf(client: TestClient, db, teacher, student_a):
    course = make_course(db, teacher, "DBMS", student_a)
    login(client, teacher.email)
    q = client.post("/api/teacher/questions", json=valid_question(course_id=course.id), headers=_h(client)).json()
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "DBMS Quiz", "duration_minutes": 10, "question_ids": [q["id"]], "course_id": course.id},
        headers=_h(client),
    ).json()
    client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id]}, headers=_h(client))
    client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=_h(client))

    login(client, student_a.email)
    dash = client.get("/api/student/dashboard").json()
    assert dash["courses"] >= 1
    courses = client.get("/api/student/courses").json()
    assert any(c["code"] == "DBMS" for c in courses)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    q0 = attempt["questions"][0]
    chosen = next(o for o in q0["options"] if o["text"] == "4")
    client.put(
        f"/api/student/attempts/{attempt['attempt_ref']}/answers/{q0['attempt_question_ref']}",
        json={"attempt_option_ref": chosen["attempt_option_ref"]},
        headers=_h(client),
    )
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", headers=_h(client))
    denied = client.get(f"/api/student/results/{attempt['attempt_ref']}/download")
    assert denied.status_code == 403

    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam['id']}/release-results", json={}, headers=_h(client))

    login(client, student_a.email)
    rows = client.get("/api/student/results").json()
    assert any(r["exam_title"] == "DBMS Quiz" and r["download_available"] for r in rows)
    pdf = client.get(f"/api/student/results/{attempt['attempt_ref']}/download")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert b"suspicion" not in pdf.content.lower()
    assert b"answer key" not in pdf.content.lower()


def test_ml_assets_require_auth(client: TestClient):
    res = client.get("/api/teacher/ml-assets/metrics.json")
    assert res.status_code in {401, 403}


def test_legacy_shuffle_still_works_without_courses(client: TestClient, teacher, student_a, student_b):
    exam = publish_exam(client, teacher, [student_a, student_b], n_questions=3)
    login(client, student_a.email)
    a = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    login(client, student_b.email)
    b = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    assert a["attempt_ref"] != b["attempt_ref"]
    assert "is_correct" not in str(a)
