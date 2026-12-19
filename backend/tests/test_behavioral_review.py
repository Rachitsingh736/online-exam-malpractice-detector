from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.models.entities import ExamAttempt, MlAttemptResult
from app.models.enums import EvidenceQuality, ScoringStatus
from tests.conftest import login
from tests.test_shuffle import _headers, publish_exam


def _events_seven_away(qref: str, t0: datetime) -> list[dict]:
    events = []
    seq = 1
    t = t0
    events.append(
        {
            "client_event_id": "view-1",
            "event_type": "QUESTION_VIEW",
            "attempt_question_ref": qref,
            "client_seq": seq,
            "client_timestamp": t.isoformat(),
        }
    )
    seq += 1
    for i in range(7):
        hide = t + timedelta(seconds=10 + i * 4)
        show = hide + timedelta(milliseconds=1960)
        events.append(
            {
                "client_event_id": f"hide-{i}",
                "event_type": "DOCUMENT_HIDDEN",
                "client_seq": seq,
                "client_timestamp": hide.isoformat(),
            }
        )
        seq += 1
        events.append(
            {
                "client_event_id": f"blur-{i}",
                "event_type": "WINDOW_BLUR",
                "client_seq": seq,
                "client_timestamp": hide.isoformat(),
            }
        )
        seq += 1
        events.append(
            {
                "client_event_id": f"show-{i}",
                "event_type": "DOCUMENT_VISIBLE",
                "client_seq": seq,
                "client_timestamp": show.isoformat(),
            }
        )
        seq += 1
        events.append(
            {
                "client_event_id": f"focus-{i}",
                "event_type": "WINDOW_FOCUS",
                "client_seq": seq,
                "client_timestamp": show.isoformat(),
            }
        )
        seq += 1
    for i in range(8):
        events.append(
            {
                "client_event_id": f"hb-{i}",
                "event_type": "HEARTBEAT",
                "client_seq": seq,
                "client_timestamp": (t + timedelta(seconds=15 * i)).isoformat(),
            }
        )
        seq += 1
    events.append(
        {
            "client_event_id": "submit-click",
            "event_type": "SUBMIT_CLICK",
            "client_seq": seq,
            "client_timestamp": (t + timedelta(seconds=113)).isoformat(),
        }
    )
    return events


def test_seven_tab_aways_require_behavioral_review_without_changing_ml(client: TestClient, teacher, student_a, db):
    exam = publish_exam(client, teacher, [student_a], n_questions=10)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    row = db.query(ExamAttempt).filter(ExamAttempt.public_ref == started["attempt_ref"]).one()
    t0 = datetime.now(timezone.utc) - timedelta(seconds=120)
    row.started_at = t0
    db.commit()
    qref = started["questions"][0]["attempt_question_ref"]
    payload = {"events": _events_seven_away(qref, t0)}
    submitted = client.post(f"/api/student/attempts/{started['attempt_ref']}/submit", json=payload, headers=_headers(client))
    assert submitted.status_code == 200, submitted.text
    db.expire_all()
    attempt = db.query(ExamAttempt).filter(ExamAttempt.public_ref == started["attempt_ref"]).one()
    ml = db.query(MlAttemptResult).filter(MlAttemptResult.attempt_id == attempt.id).one()
    ml.score = 35.94
    ml.threshold_used = 0.6814
    ml.review_flag = False
    ml.classifier_name = "RF"
    ml.scoring_status = ScoringStatus.SUCCESS.value
    ml.evidence_quality = EvidenceQuality.SUFFICIENT.value
    ml.model_version_label = None
    db.commit()
    login(client, teacher.email)
    results = client.get(f"/api/teacher/exams/{exam['id']}/results").json()
    student_row = next(r for r in results["attempts"] if r["student_id"] == student_a.id)
    assert student_row["obtained_marks"] is not None
    assert student_row["tab_away_events"] == 7
    assert student_row["model_score"] == 35.94
    assert student_row["review_flag"] is False
    assert student_row["review_alert"]["code"] == "BEHAVIORAL_REVIEW_REQUIRED"
    assert student_row["review_alert"]["label"] == "Behavioral review required"
    assert student_row["review_status"] in {None, "PENDING"}
    detail = client.get(f"/api/teacher/attempts/{student_row['attempt_id']}").json()
    assert detail["tab_away"]["tab_away_events"] == 7
    assert detail["ml"]["score"] == 35.94
    assert detail["ml"]["review_flag"] is False
    assert "Legacy model" in (detail["ml"]["model_version_label"] or "")
    assert any(item["rule_id"] == "TAB_AWAY_COUNT" for item in detail["behavioral"]["alerts"])
    assert detail["review_alert"]["code"] == "BEHAVIORAL_REVIEW_REQUIRED"
    queue = client.get("/api/teacher/integrity-reviews").json()
    assert any(item["attempt_id"] == student_row["attempt_id"] for item in queue)
    saved = client.post(
        f"/api/teacher/attempts/{student_row['attempt_id']}/review",
        json={"review_status": "REVIEWED_NEEDS_FOLLOW_UP", "teacher_notes": "Check intervals; not a verdict."},
        headers=_headers(client),
    )
    assert saved.status_code == 200
    after = client.get(f"/api/teacher/attempts/{student_row['attempt_id']}").json()
    assert after["review"]["status"] == "REVIEWED_NEEDS_FOLLOW_UP"
    assert after["obtained_marks"] == student_row["obtained_marks"]
    assert after["review_alert"]["display_code"] == "REVIEW_COMPLETED"
    assert after["review_alert"]["code"] == "BEHAVIORAL_REVIEW_REQUIRED"


def test_blur_is_not_an_extra_tab_away(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    now = datetime.now(timezone.utc)
    qref = started["questions"][0]["attempt_question_ref"]
    events = [
            {"client_event_id": "hide", "event_type": "DOCUMENT_HIDDEN", "client_seq": 1, "client_timestamp": now.isoformat()},
            {"client_event_id": "blur", "event_type": "WINDOW_BLUR", "client_seq": 2, "client_timestamp": now.isoformat()},
            {
                "client_event_id": "vis1",
                "event_type": "DOCUMENT_VISIBLE",
            "client_seq": 3,
            "client_timestamp": (now + timedelta(seconds=2)).isoformat(),
        },
    ]
    posted = client.post(
        f"/api/student/attempts/{started['attempt_ref']}/events/batch",
        json={"events": events},
        headers=_headers(client),
    )
    assert posted.status_code == 200, posted.text
    client.post(f"/api/student/attempts/{started['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    login(client, teacher.email)
    row = client.get(f"/api/teacher/exams/{exam['id']}/results").json()["attempts"][0]
    detail = client.get(f"/api/teacher/attempts/{row['attempt_id']}").json()
    assert detail["tab_away"]["tab_away_events"] == 1
    assert detail["event_counts"].get("WINDOW_BLUR") == 1
