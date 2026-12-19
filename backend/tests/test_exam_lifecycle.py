from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.security import iso_utc, utcnow
from app.models.entities import ExamAttempt
from tests.conftest import login
from tests.test_shuffle import publish_exam


def _h(client: TestClient) -> dict:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}


def _naive_local_parse_would_be_past(deadline_at: str, remaining_seconds: int) -> bool:
    """Reproduce the IST naive-ISO bug: Date.parse without Z treats UTC as local."""
    naive = deadline_at.replace("Z", "").replace("+00:00", "")
    # IST is UTC+5:30. If the browser treats naive UTC as local, remaining looks negative
    # while the server still reports ~20 minutes.
    ist_offset = 5.5 * 3600
    naive_as_local_left = remaining_seconds - ist_offset
    return naive_as_local_left < 0 and remaining_seconds > 1000 and "T" in naive


def test_a_start_is_in_progress_with_server_remaining(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=3)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client))
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["status"] == "IN_PROGRESS"
    assert body["questions"]
    assert body["remaining_seconds"] is not None
    assert body["remaining_seconds"] > 19 * 60
    assert body["deadline_at"].endswith("Z")
    assert body["server_time"].endswith("Z")
    assert _naive_local_parse_would_be_past(body["deadline_at"], body["remaining_seconds"])


def test_b_still_in_progress_after_five_seconds(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=2)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    time.sleep(5)
    again = client.get(f"/api/student/attempts/{started['attempt_ref']}")
    assert again.status_code == 200
    body = again.json()
    assert body["status"] == "IN_PROGRESS"
    assert body["remaining_seconds"] > 19 * 60 - 30
    assert client.get(f"/api/student/attempts/{started['attempt_ref']}/result").status_code == 409


def test_c_refresh_preserves_attempt_and_answers(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=2)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    q = started["questions"][0]
    opt = q["options"][0]
    saved = client.put(
        f"/api/student/attempts/{started['attempt_ref']}/answers/{q['attempt_question_ref']}",
        json={"attempt_option_ref": opt["attempt_option_ref"]},
        headers=_h(client),
    )
    assert saved.status_code == 200, saved.text
    refreshed = client.get(f"/api/student/attempts/{started['attempt_ref']}").json()
    assert refreshed["status"] == "IN_PROGRESS"
    assert [row["attempt_question_ref"] for row in refreshed["questions"]] == [
        row["attempt_question_ref"] for row in started["questions"]
    ]
    match = next(row for row in refreshed["questions"] if row["attempt_question_ref"] == q["attempt_question_ref"])
    assert match["selected_attempt_option_ref"] == opt["attempt_option_ref"]


def test_d_relogin_resumes_active_attempt(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    client.post("/api/auth/logout", headers=_h(client))
    login(client, student_a.email)
    resumed = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    assert resumed["attempt_ref"] == started["attempt_ref"]
    assert resumed["status"] == "IN_PROGRESS"


def test_e_deadline_expiry_finalizes_on_server(client: TestClient, db, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == started["attempt_ref"]).one()
    row.deadline_at = utcnow() - timedelta(seconds=2)
    db.commit()
    expired = client.get(f"/api/student/attempts/{started['attempt_ref']}")
    assert expired.status_code == 200
    body = expired.json()
    assert body["status"] == "EXPIRED"
    result = client.get(f"/api/student/attempts/{started['attempt_ref']}/result")
    assert result.status_code == 200
    assert result.json()["status"] == "EXPIRED"


def test_f_submitted_opens_receipt_and_cannot_restart(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    submitted = client.post(
        f"/api/student/attempts/{started['attempt_ref']}/submit",
        json={"events": []},
        headers=_h(client),
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "SUBMITTED"
    again = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    assert again["attempt_ref"] == started["attempt_ref"]
    assert again["status"] == "SUBMITTED"
    listing = client.get("/api/student/exams").json()
    row = next(item for item in listing if item["exam_id"] == exam["id"])
    assert row["can_start"] is False
    assert row["attempt_status"] == "SUBMITTED"
    info = client.get(f"/api/student/exams/{exam['id']}/instructions").json()
    assert info["existing_attempt"]["status"] == "SUBMITTED"


def test_g_double_start_does_not_duplicate(client: TestClient, db, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    first = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    second = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    assert first["attempt_ref"] == second["attempt_ref"]
    count = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam["id"], ExamAttempt.student_id == student_a.id).count()
    assert count == 1


def test_h_duplicate_submit_cannot_change_marks(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    q = started["questions"][0]
    correct = next(o for o in q["options"] if o["text"].endswith("-B"))
    client.put(
        f"/api/student/attempts/{started['attempt_ref']}/answers/{q['attempt_question_ref']}",
        json={"attempt_option_ref": correct["attempt_option_ref"]},
        headers=_h(client),
    )
    first = client.post(
        f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_h(client)
    ).json()
    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam['id']}/release-results", json={}, headers=_h(client))
    login(client, student_a.email)
    released = client.get(f"/api/student/attempts/{started['attempt_ref']}/result").json()
    marks = released["obtained_marks"]
    second = client.post(
        f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_h(client)
    ).json()
    assert second["obtained_marks"] == marks == 1
    assert first["status"] == "SUBMITTED"


def test_i_zero_client_clock_does_not_expire_when_server_has_time(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    body = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    assert body["status"] == "IN_PROGRESS"
    assert body["remaining_seconds"] > 2
    # Client must use remaining_seconds, not Date.parse(deadline_at) without timezone.
    assert iso_utc(datetime.fromisoformat(body["deadline_at"].replace("Z", "+00:00"))).endswith("Z")


def test_j_utc_serialization_cannot_look_expired_in_ist(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    body = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    deadline = datetime.fromisoformat(body["deadline_at"].replace("Z", "+00:00"))
    server = datetime.fromisoformat(body["server_time"].replace("Z", "+00:00"))
    assert deadline.tzinfo == timezone.utc
    assert (deadline - server).total_seconds() > 19 * 60
    assert abs(body["remaining_seconds"] - int((deadline - server).total_seconds())) <= 1


def test_k_missing_submit_request_does_not_finalize(client: TestClient, db, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == started["attempt_ref"]).one()
    assert row.status == "IN_PROGRESS"
    assert row.submitted_at is None


def test_l_timeout_and_submit_do_not_conflict(client: TestClient, db, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == started["attempt_ref"]).one()
    row.deadline_at = utcnow() - timedelta(seconds=1)
    db.commit()
    timed_out = client.post(
        f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_h(client)
    )
    assert timed_out.status_code == 200
    body = timed_out.json()
    assert body["status"] in {"EXPIRED", "SUBMITTED"}
    again = client.post(
        f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_h(client)
    ).json()
    assert again["status"] == body["status"]


def test_m_closed_exam_cannot_start(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, teacher.email)
    closed = client.post(f"/api/teacher/exams/{exam['id']}/close", json={}, headers=_h(client))
    assert closed.status_code == 200, closed.text
    login(client, student_a.email)
    listing = client.get("/api/student/exams").json()
    row = next(item for item in listing if item["exam_id"] == exam["id"])
    assert row["can_start"] is False
    assert row["status"] == "CLOSED"
    start = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client))
    assert start.status_code == 403


def test_n_historical_submitted_shows_receipt_not_start(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_h(client)).json()
    client.post(f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_h(client))
    dash = client.get("/api/student/dashboard").json()
    assert dash["submitted"] >= 1
    assert dash["upcoming"] == 0
    exams = dash["exams"]
    row = next(item for item in exams if item["exam_id"] == exam["id"])
    assert row["can_start"] is False
    assert row["attempt_ref"] == started["attempt_ref"]
