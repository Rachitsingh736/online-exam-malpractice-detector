import time
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.models.entities import ExamAttempt
from app.services.feature_engineering import compute_features
from app.services.tab_away import tab_away_report
from tests.conftest import login
from tests.test_shuffle import _headers, publish_exam


def test_tab_away_interval_duration_and_no_blur_double_count(client: TestClient, teacher, student_a, db):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    t0 = datetime.fromisoformat(attempt["started_at"].replace("Z", "+00:00"))
    time.sleep(2.2)
    t1 = datetime.now(timezone.utc)
    batch = [
        {"client_event_id": "hide-1", "event_type": "WINDOW_BLUR", "client_seq": 1, "client_timestamp": t0.isoformat()},
        {"client_event_id": "hide-2", "event_type": "DOCUMENT_HIDDEN", "client_seq": 2, "client_timestamp": t0.isoformat()},
        {"client_event_id": "hide-3", "event_type": "DOCUMENT_VISIBLE", "client_seq": 3, "client_timestamp": t1.isoformat()},
        {"client_event_id": "hide-4", "event_type": "WINDOW_FOCUS", "client_seq": 4, "client_timestamp": t1.isoformat()},
    ]
    posted = client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/events/batch",
        json={"events": batch},
        headers=_headers(client),
    )
    assert posted.status_code == 200, posted.text
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    db.expire_all()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == attempt["attempt_ref"]).one()
    report = tab_away_report(row, list(row.events))
    assert report["tab_away_events"] == 1
    assert report["returns"] == 1
    assert report["incomplete_intervals"] == 0
    assert 2 <= report["total_away_seconds"] <= 6
    assert report["intervals"][0]["quality"] == "COMPLETE"
    feats = compute_features(db, row)
    assert feats["raw"]["tab_switch_count"] == 1
    assert feats["raw"]["focus_loss_count"] == 1
    login(client, teacher.email)
    detail = client.get(f"/api/teacher/attempts/{row.id}").json()
    assert detail["tab_away"]["tab_away_events"] == 1
    assert "question_activity" in detail
    assert detail["ml"]["threshold_display"] is None or isinstance(detail["ml"]["threshold_display"], (int, float))


def test_incomplete_tab_away_closed_at_submit(client: TestClient, teacher, student_a, db):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    t0 = datetime.now(timezone.utc)
    client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/events/batch",
        json={
            "events": [
                {
                    "client_event_id": "open-hide",
                    "event_type": "DOCUMENT_HIDDEN",
                    "client_seq": 1,
                    "client_timestamp": t0.isoformat(),
                }
            ]
        },
        headers=_headers(client),
    )
    client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    db.expire_all()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == attempt["attempt_ref"]).one()
    report = tab_away_report(row, list(row.events))
    assert report["tab_away_events"] == 1
    assert report["incomplete_intervals"] == 1
    assert report["intervals"][0]["quality"] == "INCOMPLETE"
