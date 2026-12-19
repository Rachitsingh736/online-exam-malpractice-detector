from fastapi.testclient import TestClient

from tests.conftest import login


def valid_question(**overrides):
    payload = {
        "text": "What is 2+2?",
        "topic": "Math",
        "difficulty": "Easy",
        "marks": 1,
        "options": [
            {"text": "1", "is_correct": False},
            {"text": "2", "is_correct": False},
            {"text": "4", "is_correct": True},
            {"text": "5", "is_correct": False},
        ],
    }
    payload.update(overrides)
    return payload


def test_question_validation(client: TestClient, teacher):
    login(client, teacher.email)
    csrf = client.cookies.get("csrf_token")
    headers = {"X-CSRF-Token": csrf or ""}
    bad = valid_question(options=[{"text": "only", "is_correct": True}])
    assert client.post("/api/teacher/questions", json=bad, headers=headers).status_code == 400
    five = valid_question()
    five["options"].append({"text": "6", "is_correct": False})
    assert client.post("/api/teacher/questions", json=five, headers=headers).status_code == 400
    multi = valid_question()
    multi["options"][0]["is_correct"] = True
    assert client.post("/api/teacher/questions", json=multi, headers=headers).status_code == 400
    ok = client.post("/api/teacher/questions", json=valid_question(), headers=headers)
    assert ok.status_code == 200


def test_publish_snapshot_survives_bank_edit(client: TestClient, teacher, student_a):
    login(client, teacher.email)
    csrf = client.cookies.get("csrf_token")
    headers = {"X-CSRF-Token": csrf or ""}
    q = client.post("/api/teacher/questions", json=valid_question(), headers=headers).json()
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Quiz", "duration_minutes": 10, "question_ids": [q["id"]], "instructions": "Read"},
        headers=headers,
    ).json()
    client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id]}, headers=headers)
    pub = client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=headers)
    assert pub.status_code == 200
    edited = valid_question(text="CHANGED TEXT")
    client.put(f"/api/teacher/questions/{q['id']}", json=edited, headers=headers)
    frozen = client.get(f"/api/teacher/exams/{exam['id']}").json()
    assert frozen["questions"][0]["text"] == "What is 2+2?"
    draft_edit = client.put(
        f"/api/teacher/exams/{exam['id']}", json={"title": "Nope"}, headers=headers
    )
    assert draft_edit.status_code == 409


def test_cannot_publish_empty(client: TestClient, teacher, student_a):
    login(client, teacher.email)
    csrf = client.cookies.get("csrf_token")
    headers = {"X-CSRF-Token": csrf or ""}
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Empty", "duration_minutes": 10, "question_ids": []},
        headers=headers,
    ).json()
    res = client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=headers)
    assert res.status_code == 400
