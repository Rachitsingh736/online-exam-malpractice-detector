from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.services.feature_engineering import compute_features
from tests.conftest import login
from tests.test_shuffle import _headers, publish_exam


def test_event_dedup_and_reject(client: TestClient, teacher, student_a, db):
    exam = publish_exam(client, teacher, [student_a], n_questions=2)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    qref = attempt["questions"][0]["attempt_question_ref"]
    now = datetime.now(timezone.utc).isoformat()
    events = [
        {
            "client_event_id": "evt-1",
            "event_type": "DOCUMENT_HIDDEN",
            "client_seq": 1,
            "client_timestamp": now,
        },
        {
            "client_event_id": "evt-1",
            "event_type": "DOCUMENT_HIDDEN",
            "client_seq": 1,
            "client_timestamp": now,
        },
        {
            "client_event_id": "evt-2",
            "event_type": "WINDOW_BLUR",
            "client_seq": 2,
            "client_timestamp": now,
        },
        {
            "client_event_id": "evt-3",
            "event_type": "NOT_A_REAL_EVENT",
            "client_seq": 3,
            "client_timestamp": now,
        },
        {
            "client_event_id": "evt-4",
            "event_type": "QUESTION_VIEW",
            "attempt_question_ref": qref,
            "client_seq": 4,
            "client_timestamp": now,
        },
    ]
    res = client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/events/batch",
        json={"events": events},
        headers=_headers(client),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["accepted"] == 3
    assert body["duplicates"] == 1
    assert body["rejected"] == 1

    oversized = [
        {
            "client_event_id": f"evt-oversize-{i}",
            "event_type": "HEARTBEAT",
            "client_seq": 10 + i,
            "client_timestamp": now,
        }
        for i in range(21)
    ]
    too_big = client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/events/batch",
        json={"events": oversized},
        headers=_headers(client),
    )
    assert too_big.status_code == 422


def test_tab_switch_not_double_counted_with_blur(client: TestClient, teacher, student_a, db):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    now = datetime.now(timezone.utc).isoformat()
    batch = [
        {"client_event_id": f"evt-{i}", "event_type": etype, "client_seq": i, "client_timestamp": now}
        for i, etype in enumerate(["WINDOW_BLUR", "DOCUMENT_HIDDEN", "DOCUMENT_VISIBLE", "WINDOW_FOCUS"], start=1)
    ]
    posted = client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/events/batch",
        json={"events": batch},
        headers=_headers(client),
    )
    assert posted.status_code == 200, posted.text
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", headers=_headers(client))
    from app.models.entities import ExamAttempt

    db.expire_all()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == attempt["attempt_ref"]).one()
    feats = compute_features(db, row)
    assert feats["raw"]["tab_switch_count"] == 1
    assert feats["raw"]["focus_loss_count"] == 1
    assert "obtained_marks" not in feats["ml"]
    assert "display_position" not in feats["ml"]


def test_no_model_means_no_fake_score(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    q = attempt["questions"][0]
    client.put(
        f"/api/student/attempts/{attempt['attempt_ref']}/answers/{q['attempt_question_ref']}",
        json={"attempt_option_ref": q["options"][0]["attempt_option_ref"]},
        headers=_headers(client),
    )
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", headers=_headers(client))
    login(client, teacher.email)
    results = client.get(f"/api/teacher/exams/{exam['id']}/results").json()["attempts"]
    row = results[0]
    assert row["model_score"] is None
    assert row["scoring_status"] in (None, "NOT_TRAINED", "FAILED", "INSUFFICIENT_DATA")
    detail = client.get(f"/api/teacher/attempts/{row['attempt_id']}").json()
    assert "not proof of malpractice" in detail["disclaimer"].lower()
    student_view = login(client, student_a.email) or client
    result = client.get(f"/api/student/attempts/{attempt['attempt_ref']}/result").json()
    assert "review_flag" not in result
    assert "model_score" not in result
