from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.models.entities import ExamAttempt
from tests.conftest import login
from tests.test_questions_exams import valid_question
from tests.test_shuffle import _headers, publish_exam
from tests.test_upgrade import make_course


def test_short_attempt_is_insufficient_not_honesty(client: TestClient, teacher, student_a, db):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    now = datetime.now(timezone.utc).isoformat()
    qref = attempt["questions"][0]["attempt_question_ref"]
    submitted = client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/submit",
        json={
            "events": [
                {
                    "client_event_id": "view-1",
                    "event_type": "QUESTION_VIEW",
                    "attempt_question_ref": qref,
                    "client_seq": 1,
                    "client_timestamp": now,
                }
            ]
        },
        headers=_headers(client),
    )
    assert submitted.status_code == 200
    login(client, teacher.email)
    row = client.get(f"/api/teacher/exams/{exam['id']}/results").json()["attempts"][0]
    detail = client.get(f"/api/teacher/attempts/{row['attempt_id']}").json()
    assert detail["ml"]["evidence_quality"] in {"INSUFFICIENT", "INCOMPLETE"}
    assert detail["ml"]["review_flag"] is None
    assert "Insufficient Behavioral Data" in (detail["ml"]["evidence"]["message"] or "")
    assert detail["review"]["status"] == "PENDING"
    db.expire_all()
    stored = db.query(ExamAttempt).filter(ExamAttempt.public_ref == attempt["attempt_ref"]).one()
    events = stored.events
    assert any(e.event_type == "QUESTION_VIEW" for e in events)


def test_submit_is_idempotent_and_keeps_marks(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    q = attempt["questions"][0]
    correct = next(o for o in q["options"] if o["text"].endswith("-B"))
    client.put(
        f"/api/student/attempts/{attempt['attempt_ref']}/answers/{q['attempt_question_ref']}",
        json={"attempt_option_ref": correct["attempt_option_ref"]},
        headers=_headers(client),
    )
    first = client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    second = client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    assert first.status_code == 200
    assert second.status_code == 200
    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam['id']}/release-results", json={}, headers=_headers(client))
    login(client, student_a.email)
    result = client.get(f"/api/student/attempts/{attempt['attempt_ref']}/result").json()
    assert result["obtained_marks"] == 1


def test_review_not_created_until_saved(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    login(client, teacher.email)
    row = client.get(f"/api/teacher/exams/{exam['id']}/results").json()["attempts"][0]
    detail = client.get(f"/api/teacher/attempts/{row['attempt_id']}").json()
    assert detail["review"]["status"] == "PENDING"
    assert detail["review"]["reviewed_at"] is None
    saved = client.post(
        f"/api/teacher/attempts/{row['attempt_id']}/review",
        json={"review_status": "REVIEWED_NO_ISSUE", "teacher_notes": "Independent check"},
        headers=_headers(client),
    )
    assert saved.status_code == 200
    again = client.get(f"/api/teacher/attempts/{row['attempt_id']}").json()
    assert again["review"]["status"] == "REVIEWED_NO_ISSUE"
    assert again["review"]["history"][0]["new_status"] == "REVIEWED_NO_ISSUE"


def test_integrity_queue_is_course_scoped(client: TestClient, db, teacher, student_a, student_b):
    from app.core.security import hash_password
    from app.models.entities import User
    from app.models.enums import UserRole

    teacher_b = User(
        full_name="Other Teacher",
        email="other.teacher@example.com",
        password_hash=hash_password("Password123!"),
        role=UserRole.TEACHER.value,
    )
    db.add(teacher_b)
    db.commit()
    db.refresh(teacher_b)
    course_a = make_course(db, teacher, "INTA", student_a)
    make_course(db, teacher_b, "INTB", student_b)
    login(client, teacher.email)
    q = client.post("/api/teacher/questions", json=valid_question(course_id=course_a.id), headers=_headers(client)).json()
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Integrity A", "duration_minutes": 10, "question_ids": [q["id"]], "course_id": course_a.id},
        headers=_headers(client),
    ).json()
    client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id]}, headers=_headers(client))
    client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=_headers(client))
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    client.post(f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    login(client, teacher_b.email)
    foreign = client.get("/api/teacher/integrity-reviews").json()
    assert all(row["exam_title"] != "Integrity A" for row in foreign)
    login(client, teacher.email)
    mine = client.get("/api/teacher/integrity-reviews").json()
    assert any(row["exam_title"] == "Integrity A" for row in mine)


def test_pdf_forbidden_for_other_student(client: TestClient, teacher, student_a, student_b):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam['id']}/release-results", json={}, headers=_headers(client))
    login(client, student_b.email)
    stolen = client.get(f"/api/student/results/{attempt['attempt_ref']}/download")
    assert stolen.status_code == 404
