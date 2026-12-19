from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.entities import Exam, ExamAssignment, StudentCourseEnrollment, User
from app.models.enums import EnrollmentStatus
from app.core.security import hash_password
from tests.conftest import login
from tests.test_admin_assignment import _admin, _csrf
from tests.test_offering_scope import _structure
from tests.test_questions_exams import valid_question
from tests.test_upgrade import make_course


def _headers(client: TestClient, email: str) -> dict:
    login(client, email)
    return _csrf(client)


def test_late_enrollment_does_not_count_inaccessible_exams(client: TestClient, db: Session, teacher, student_a, student_b):
    admin = _admin(db)
    csa = make_course(db, teacher, "24M11CA115")
    late = User(
        full_name="Late Enrollee",
        email="late.enrollee@example.com",
        password_hash=hash_password("Password123!"),
        role="STUDENT",
        is_active=True,
    )
    db.add(late)
    db.commit()
    login(client, admin.email)
    offering_a, offering_b = _structure(client, csa.id)
    client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client))
    db.add(StudentCourseEnrollment(course_id=csa.id, student_id=student_a.id, offering_id=offering_a, status=EnrollmentStatus.ACTIVE.value))
    db.add(StudentCourseEnrollment(course_id=csa.id, student_id=late.id, offering_id=offering_a, status=EnrollmentStatus.ACTIVE.value))
    db.add(StudentCourseEnrollment(course_id=csa.id, student_id=student_b.id, offering_id=offering_b, status=EnrollmentStatus.ACTIVE.value))
    db.commit()

    headers = _headers(client, teacher.email)
    q = client.post("/api/teacher/questions", json=valid_question(course_id=csa.id), headers=headers).json()
    draft = client.post(
        "/api/teacher/exams",
        json={"title": "CSA Draft", "duration_minutes": 20, "course_id": csa.id, "offering_id": offering_a, "question_ids": [q["id"]], "assignment_policy": "SELECTED"},
        headers=headers,
    ).json()
    published = client.post(
        "/api/teacher/exams",
        json={"title": "CSA Upcoming Quiz", "duration_minutes": 20, "course_id": csa.id, "offering_id": offering_a, "question_ids": [q["id"]], "assignment_policy": "SELECTED"},
        headers=headers,
    ).json()
    assert client.post(f"/api/teacher/exams/{published['id']}/assign", json={"student_ids": [student_a.id], "assignment_policy": "SELECTED"}, headers=headers).status_code == 200
    assert client.post(f"/api/teacher/exams/{published['id']}/publish", json={}, headers=headers).status_code == 200

    login(client, late.email)
    courses = client.get("/api/student/courses").json()
    csa_card = next(row for row in courses if row["code"] == "24M11CA115")
    assert csa_card["exam_count"] == 0
    dash = client.get("/api/student/dashboard").json()
    assert dash["exams"] == []
    assert dash["available"] == 0
    start = client.post(f"/api/student/exams/{published['id']}/start", headers=_csrf(client))
    assert start.status_code == 403
    draft_start = client.post(f"/api/student/exams/{draft['id']}/start", headers=_csrf(client))
    assert draft_start.status_code == 403

    headers = _headers(client, teacher.email)
    assigned = client.post(
        f"/api/teacher/exams/{published['id']}/assign",
        json={"student_ids": [], "assignment_policy": "ALL_ENROLLED"},
        headers=headers,
    )
    assert assigned.status_code == 200, assigned.text
    assert late.id in assigned.json()["assigned_student_ids"]

    login(client, late.email)
    dash = client.get("/api/student/dashboard").json()
    assert len(dash["exams"]) == 1
    assert dash["exams"][0]["category"] == "available"
    assert dash["available"] == 1
    courses = client.get("/api/student/courses").json()
    assert next(row for row in courses if row["code"] == "24M11CA115")["exam_count"] == 1
    filtered = client.get(f"/api/student/exams?offering_id={offering_a}").json()
    assert len(filtered) == 1
    started = client.post(f"/api/student/exams/{published['id']}/start", headers=_csrf(client))
    assert started.status_code == 200, started.text
    q0 = started.json()["questions"][0]
    client.put(
        f"/api/student/attempts/{started.json()['attempt_ref']}/answers/{q0['attempt_question_ref']}",
        json={"attempt_option_ref": q0["options"][0]["attempt_option_ref"]},
        headers=_csrf(client),
    )
    submitted = client.post(
        f"/api/student/attempts/{started.json()['attempt_ref']}/submit",
        json={"events": []},
        headers=_csrf(client),
    )
    assert submitted.status_code == 200, submitted.text

    headers = _headers(client, teacher.email)
    results = client.get(f"/api/teacher/exams/{published['id']}/results", headers=headers).json()
    emails = {row["student_email"] for row in results["attempts"]}
    assert late.email in emails
    client.post(f"/api/teacher/exams/{published['id']}/release-results", json={}, headers=headers)
    login(client, late.email)
    my_results = client.get("/api/student/results").json()
    assert any(row["exam_id"] == published["id"] for row in my_results)

    login(client, student_b.email)
    other = client.get("/api/student/dashboard").json()
    assert published["id"] not in {row["exam_id"] for row in other["exams"]}


def test_selected_policy_does_not_admit_unenrolled_or_draft(client: TestClient, db: Session, teacher, student_a):
    course = make_course(db, teacher, "DBMS", student_a)
    headers = _headers(client, teacher.email)
    q = client.post("/api/teacher/questions", json=valid_question(course_id=course.id), headers=headers).json()
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    end = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    exam = client.post(
        "/api/teacher/exams",
        json={
            "title": "Future quiz",
            "duration_minutes": 10,
            "course_id": course.id,
            "question_ids": [q["id"]],
            "assignment_policy": "SELECTED",
            "availability_start_at": future,
            "availability_end_at": end,
        },
        headers=headers,
    ).json()
    client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id], "assignment_policy": "SELECTED"}, headers=headers)
    client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=headers)
    login(client, student_a.email)
    dash = client.get("/api/student/dashboard").json()
    row = next(item for item in dash["exams"] if item["exam_id"] == exam["id"])
    assert row["category"] == "upcoming"
    assert row["can_start"] is False
    assert client.post(f"/api/student/exams/{exam['id']}/start", headers=_csrf(client)).status_code == 403
