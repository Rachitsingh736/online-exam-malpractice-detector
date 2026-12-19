from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import login
from tests.test_questions_exams import valid_question


def _headers(client: TestClient) -> dict:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}


def publish_exam(client: TestClient, teacher, students, n_questions: int = 4) -> dict:
    login(client, teacher.email)
    headers = _headers(client)
    qids = []
    for i in range(n_questions):
        payload = valid_question(text=f"Question {i+1} about item {i}?")
        payload["options"] = [
            {"text": f"Q{i}-A", "is_correct": False},
            {"text": f"Q{i}-B", "is_correct": True},
            {"text": f"Q{i}-C", "is_correct": False},
            {"text": f"Q{i}-D", "is_correct": False},
        ]
        qids.append(client.post("/api/teacher/questions", json=payload, headers=headers).json()["id"])
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Shuffle Exam", "duration_minutes": 20, "question_ids": qids, "instructions": "Go"},
        headers=headers,
    ).json()
    client.post(
        f"/api/teacher/exams/{exam['id']}/assign",
        json={"student_ids": [s.id for s in students]},
        headers=headers,
    )
    published = client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=headers)
    assert published.status_code == 200, published.text
    return published.json()


def test_twenty_questions_independent_permutations(client: TestClient, teacher, student_a, student_b):
    exam = publish_exam(client, teacher, [student_a, student_b], n_questions=20)
    login(client, student_a.email)
    a = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    login(client, student_b.email)
    b = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    assert len(a["questions"]) == 20
    assert [q["display_number"] for q in a["questions"]] == list(range(1, 21))
    assert "is_correct" not in str(a)
    login(client, student_a.email)
    again = client.get(f"/api/student/attempts/{a['attempt_ref']}").json()
    assert [q["attempt_question_ref"] for q in again["questions"]] == [q["attempt_question_ref"] for q in a["questions"]]
    for student_payload in (a, b):
        for q in student_payload["questions"]:
            correct = next(o for o in q["options"] if o["text"].endswith("-B"))
            client_login = student_a.email if student_payload is a else student_b.email
            login(client, client_login)
            client.put(
                f"/api/student/attempts/{student_payload['attempt_ref']}/answers/{q['attempt_question_ref']}",
                json={"attempt_option_ref": correct["attempt_option_ref"]},
                headers=_headers(client),
            )
        login(client, student_a.email if student_payload is a else student_b.email)
        client.post(f"/api/student/attempts/{student_payload['attempt_ref']}/submit", json={"events": []}, headers=_headers(client))
    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam['id']}/release-results", json={}, headers=_headers(client))
    results = client.get(f"/api/teacher/exams/{exam['id']}/results").json()["attempts"]
    marks = {row["student_email"]: row["obtained_marks"] for row in results}
    assert marks[student_a.email] == marks[student_b.email] == 20


def test_permutation_complete_and_persistent(client: TestClient, teacher, student_a, student_b):
    exam = publish_exam(client, teacher, [student_a, student_b], n_questions=5)
    login(client, student_a.email)
    first = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client))
    assert first.status_code == 200, first.text
    payload = first.json()
    assert "is_correct" not in str(payload)
    assert "correct_option" not in str(payload).lower()
    nums = [q["display_number"] for q in payload["questions"]]
    assert nums == list(range(1, 6))
    refs = [q["attempt_question_ref"] for q in payload["questions"]]
    assert len(set(refs)) == 5
    for q in payload["questions"]:
        labels = [o["label"] for o in q["options"]]
        assert labels == ["A", "B", "C", "D"]
        assert len({o["attempt_option_ref"] for o in q["options"]}) == 4
    second = client.get(f"/api/student/attempts/{payload['attempt_ref']}")
    assert [q["attempt_question_ref"] for q in second.json()["questions"]] == refs
    again = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client))
    assert again.json()["attempt_ref"] == payload["attempt_ref"]

    login(client, student_b.email)
    other = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    other_refs = [q["attempt_question_ref"] for q in other["questions"]]
    assert other["attempt_ref"] != payload["attempt_ref"]
    # Different students almost always differ; property: both complete permutations.
    assert len(set(other_refs)) == 5


def test_grading_uses_original_option_identity(client: TestClient, teacher, student_a, student_b):
    exam = publish_exam(client, teacher, [student_a, student_b], n_questions=3)
    answers_by_student = {}
    for student in (student_a, student_b):
        login(client, student.email)
        attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
        for q in attempt["questions"]:
            correct = next(o for o in q["options"] if o["text"].endswith("-B"))
            client.put(
                f"/api/student/attempts/{attempt['attempt_ref']}/answers/{q['attempt_question_ref']}",
                json={"attempt_option_ref": correct["attempt_option_ref"]},
                headers=_headers(client),
            )
        submitted = client.post(
            f"/api/student/attempts/{attempt['attempt_ref']}/submit", headers=_headers(client)
        )
        assert submitted.status_code == 200
        answers_by_student[student.email] = attempt
    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam['id']}/release-results", json={}, headers=_headers(client))
    results = client.get(f"/api/teacher/exams/{exam['id']}/results").json()["attempts"]
    marks = {row["student_email"]: row["obtained_marks"] for row in results}
    assert marks[student_a.email] == marks[student_b.email] == 3


def test_forged_option_ref_rejected(client: TestClient, teacher, student_a, student_b):
    exam = publish_exam(client, teacher, [student_a, student_b], n_questions=2)
    login(client, student_a.email)
    a = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    login(client, student_b.email)
    b = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    foreign = b["questions"][0]["options"][0]["attempt_option_ref"]
    qref = a["questions"][0]["attempt_question_ref"]
    login(client, student_a.email)
    res = client.put(
        f"/api/student/attempts/{a['attempt_ref']}/answers/{qref}",
        json={"attempt_option_ref": foreign},
        headers=_headers(client),
    )
    assert res.status_code == 400
    leak = client.get(f"/api/student/attempts/{b['attempt_ref']}")
    assert leak.status_code == 404


def test_autosave_change_count(client: TestClient, teacher, student_a):
    exam = publish_exam(client, teacher, [student_a], n_questions=1)
    login(client, student_a.email)
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_headers(client)).json()
    q = attempt["questions"][0]
    o1, o2 = q["options"][0], q["options"][1]
    url = f"/api/student/attempts/{attempt['attempt_ref']}/answers/{q['attempt_question_ref']}"
    first = client.put(url, json={"attempt_option_ref": o1["attempt_option_ref"]}, headers=_headers(client)).json()
    assert first["changed_count"] == 0
    client.put(url, json={"attempt_option_ref": o1["attempt_option_ref"]}, headers=_headers(client))
    second = client.put(url, json={"attempt_option_ref": o2["attempt_option_ref"]}, headers=_headers(client)).json()
    assert second["changed_count"] == 1
