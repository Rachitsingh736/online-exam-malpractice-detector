from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.entities import QuestionBankOption, QuestionBankQuestion, StudentCourseEnrollment, User
from app.models.enums import EnrollmentStatus
from tests.conftest import login
from tests.test_admin_assignment import _admin, _csrf
from tests.test_offering_scope import _structure
from tests.test_questions_exams import valid_question
from tests.test_upgrade import make_course

REPORTED_ID = "00000000000040008000000000000001"


def _login_headers(client: TestClient, email: str) -> dict:
    login(client, email)
    return _csrf(client)


def _question_payload(text: str, course_id: str, marks: int = 2, **extra):
    body = valid_question(text=text, marks=marks, course_id=course_id, topic=extra.get("topic", "Pipelining"))
    if extra.get("difficulty"):
        body["difficulty"] = extra["difficulty"]
    return body


def _insert_reported(db: Session, teacher: User, course_id: str) -> QuestionBankQuestion:
    row = QuestionBankQuestion(
        id=REPORTED_ID,
        teacher_id=teacher.id,
        course_id=course_id,
        text="A hazard in a pipeline is:",
        topic="Pipelining",
        difficulty="Medium",
        marks=2,
    )
    db.add(row)
    db.flush()
    for idx, (text, correct) in enumerate(
        [("A stall", False), ("A situation that prevents the next instruction from executing in its designated clock cycle", True), ("Cache miss only", False), ("Interrupt", False)],
        start=1,
    ):
        db.add(QuestionBankOption(question_id=row.id, text=text, original_position=idx, is_correct=correct))
    db.commit()
    db.refresh(row)
    return row


def test_reported_csa_question_is_eligible_and_draft_saves_once(client: TestClient, db: Session, teacher, student_a):
    admin = _admin(db)
    csa = make_course(db, teacher, "24M11CA115")
    csa.title = "Computer System Architecture"
    db.commit()
    teacher_b = User(
        full_name="CSA Section B",
        email="csab@example.com",
        password_hash=hash_password("Password123!"),
        role="TEACHER",
        is_active=True,
    )
    db.add(teacher_b)
    db.commit()
    login(client, admin.email)
    offering_a, offering_b = _structure(client, csa.id)
    assert client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client)).status_code == 200
    assert client.post(f"/api/admin/offerings/{offering_b}/teachers/{teacher_b.id}", headers=_csrf(client)).status_code == 200
    db.add(StudentCourseEnrollment(course_id=csa.id, student_id=student_a.id, offering_id=offering_a, status=EnrollmentStatus.ACTIVE.value))
    db.commit()
    _insert_reported(db, teacher, csa.id)

    headers = _login_headers(client, teacher.email)
    qids = [REPORTED_ID]
    for i in range(9):
        created = client.post("/api/teacher/questions", json=_question_payload(f"CSA item {i+2}?", csa.id), headers=headers)
        assert created.status_code == 200, created.text
        qids.append(created.json()["id"])

    listed = client.get(f"/api/teacher/questions?course_id={csa.id}&for_exam=true", headers=headers)
    assert listed.status_code == 200
    listed_ids = {row["id"] for row in listed.json()}
    assert set(qids) <= listed_ids

    payload = {
        "title": "CSA Demo Exam",
        "duration_minutes": 25,
        "instructions": "Closed book",
        "course_id": csa.id,
        "offering_id": offering_a,
        "question_ids": qids,
    }
    first = client.post("/api/teacher/exams", json=payload, headers=headers)
    assert first.status_code == 200, first.text
    exam = first.json()
    assert exam["status"] == "DRAFT"
    assert exam["question_count"] == 10
    assert exam["total_marks"] == 20
    assert exam["offering_id"] == offering_a
    assert REPORTED_ID in {q["source_question_id"] for q in exam["questions"]}

    second = client.post("/api/teacher/exams", json=payload, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["id"] == exam["id"]

    other_section = client.get(f"/api/teacher/offerings/{offering_b}/students", headers=headers)
    assert other_section.status_code == 403
    roster = client.get(f"/api/teacher/offerings/{offering_a}/students", headers=headers)
    assert student_a.email in {row["email"] for row in roster.json()}

    assigned = client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id]}, headers=headers)
    assert assigned.status_code == 200, assigned.text
    published = client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=headers)
    assert published.status_code == 200, published.text

    login(client, student_a.email)
    dash = client.get("/api/student/exams")
    assert dash.status_code == 200
    assert exam["id"] in {row["exam_id"] for row in dash.json()}
    started = client.post(f"/api/student/exams/{exam['id']}/start", headers=_csrf(client))
    assert started.status_code == 200, started.text
    attempt = started.json()
    for question in attempt["questions"]:
        option = question["options"][0]
        client.put(
            f"/api/student/attempts/{attempt['attempt_ref']}/answers/{question['attempt_question_ref']}",
            json={"attempt_option_ref": option["attempt_option_ref"]},
            headers=_csrf(client),
        )
    submitted = client.post(
        f"/api/student/attempts/{attempt['attempt_ref']}/submit",
        json={"events": []},
        headers=_csrf(client),
    )
    assert submitted.status_code == 200, submitted.text

    headers = _login_headers(client, teacher.email)
    results = client.get(f"/api/teacher/exams/{exam['id']}/results", headers=headers)
    assert results.status_code == 200
    assert results.json()["attempts"]
    attempt_id = results.json()["attempts"][0]["attempt_id"]
    integrity = client.get(f"/api/teacher/attempts/{attempt_id}", headers=headers)
    assert integrity.status_code == 200, integrity.text


def test_eligible_list_matches_create_validator_and_sharing_rules(client: TestClient, db: Session, teacher, student_a):
    admin = _admin(db)
    csa = make_course(db, teacher, "CSA")
    dbms = make_course(db, teacher, "DBMS")
    other = User(
        full_name="Other CSA teacher",
        email="othercsa@example.com",
        password_hash=hash_password("Password123!"),
        role="TEACHER",
        is_active=True,
    )
    outsider = User(
        full_name="Java teacher",
        email="java@example.com",
        password_hash=hash_password("Password123!"),
        role="TEACHER",
        is_active=True,
    )
    db.add_all([other, outsider])
    db.commit()
    java = make_course(db, outsider, "JAVA")
    login(client, admin.email)
    offering_a, offering_b = _structure(client, csa.id)
    client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client))
    client.post(f"/api/admin/offerings/{offering_b}/teachers/{other.id}", headers=_csrf(client))

    owner = _login_headers(client, teacher.email)
    shared = client.post("/api/teacher/questions", json=_question_payload("Shared CSA cache?", csa.id), headers=owner)
    dbms_q = client.post("/api/teacher/questions", json=_question_payload("What is a transaction?", dbms.id, topic="SQL"), headers=owner)
    assert shared.status_code == 200 and dbms_q.status_code == 200
    private = QuestionBankQuestion(teacher_id=teacher.id, course_id=None, text="Private unscoped item?", marks=1)
    db.add(private)
    db.flush()
    for idx, text in enumerate(["a", "b", "c", "d"], start=1):
        db.add(QuestionBankOption(question_id=private.id, text=text, original_position=idx, is_correct=idx == 1))
    db.commit()

    peer = _login_headers(client, other.email)
    listed = client.get(f"/api/teacher/questions?course_id={csa.id}&for_exam=true", headers=peer).json()
    ids = {row["id"] for row in listed}
    assert shared.json()["id"] in ids
    assert dbms_q.json()["id"] not in ids
    assert private.id not in ids
    created = client.post(
        "/api/teacher/exams",
        json={
            "title": "Peer CSA quiz",
            "duration_minutes": 20,
            "course_id": csa.id,
            "offering_id": offering_b,
            "question_ids": [row["id"] for row in listed],
        },
        headers=peer,
    )
    assert created.status_code == 200, created.text

    blocked_dbms = client.post(
        "/api/teacher/exams",
        json={
            "title": "Wrong subject",
            "duration_minutes": 20,
            "course_id": csa.id,
            "offering_id": offering_b,
            "question_ids": [dbms_q.json()["id"]],
        },
        headers=peer,
    )
    assert blocked_dbms.status_code == 400
    detail = blocked_dbms.json()["detail"]
    assert detail["code"] == "QUESTION_NOT_ELIGIBLE"
    assert detail["reason"] == "wrong_subject"
    assert "Question " + dbms_q.json()["id"] + " is not available" not in str(detail)
    assert detail.get("question_title") in {None, "What is a transaction?"}

    blocked_private = client.post(
        "/api/teacher/exams",
        json={"title": "Private", "duration_minutes": 10, "offering_id": offering_b, "question_ids": [private.id]},
        headers=peer,
    )
    assert blocked_private.status_code == 400
    assert blocked_private.json()["detail"]["question_title"] is None

    owner = _login_headers(client, teacher.email)
    archived = client.post("/api/teacher/questions", json=_question_payload("Soon archived?", csa.id), headers=owner)
    assert client.delete(f"/api/teacher/questions/{archived.json()['id']}", headers=owner).status_code == 200
    listed_after = {row["id"] for row in client.get(f"/api/teacher/questions?course_id={csa.id}&for_exam=true", headers=owner).json()}
    assert archived.json()["id"] not in listed_after
    rejected_archived = client.post(
        "/api/teacher/exams",
        json={
            "title": "Archived mix",
            "duration_minutes": 15,
            "course_id": csa.id,
            "offering_id": offering_a,
            "question_ids": [shared.json()["id"], archived.json()["id"]],
        },
        headers=owner,
    )
    assert rejected_archived.status_code == 400
    assert rejected_archived.json()["detail"]["reason"] == "archived"

    outsider_h = _login_headers(client, outsider.email)
    steal = client.post(
        "/api/teacher/exams",
        json={"title": "Java exam with CSA", "duration_minutes": 10, "course_id": java.id, "question_ids": [shared.json()["id"]]},
        headers=outsider_h,
    )
    assert steal.status_code == 400


def test_archive_after_draft_blocks_publish_and_snapshot_stays(client: TestClient, db: Session, teacher, student_a):
    admin = _admin(db)
    csa = make_course(db, teacher, "CSA2", student_a)
    login(client, admin.email)
    offering_a, _offering_b = _structure(client, csa.id)
    client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client))
    db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.student_id == student_a.id).update(
        {StudentCourseEnrollment.offering_id: offering_a}
    )
    db.commit()
    headers = _login_headers(client, teacher.email)
    q = client.post("/api/teacher/questions", json=_question_payload("Live pipeline question?", csa.id), headers=headers).json()
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Draft then archive", "duration_minutes": 10, "course_id": csa.id, "offering_id": offering_a, "question_ids": [q["id"]]},
        headers=headers,
    ).json()
    assert client.delete(f"/api/teacher/questions/{q['id']}", headers=headers).status_code == 200
    client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id]}, headers=headers)
    publish = client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=headers)
    assert publish.status_code == 400
    assert publish.json()["detail"]["reason"] == "archived"

    replacement = client.post("/api/teacher/questions", json=_question_payload("Replacement CSA?", csa.id), headers=headers).json()
    exam2 = client.post(
        "/api/teacher/exams",
        json={"title": "Snapshot exam", "duration_minutes": 10, "course_id": csa.id, "offering_id": offering_a, "question_ids": [replacement["id"]]},
        headers=headers,
    ).json()
    client.post(f"/api/teacher/exams/{exam2['id']}/assign", json={"student_ids": [student_a.id]}, headers=headers)
    assert client.post(f"/api/teacher/exams/{exam2['id']}/publish", json={}, headers=headers).status_code == 200
    client.put(
        f"/api/teacher/questions/{replacement['id']}",
        json=_question_payload("CHANGED AFTER PUBLISH", csa.id),
        headers=headers,
    )
    frozen = client.get(f"/api/teacher/exams/{exam2['id']}", headers=headers).json()
    assert frozen["questions"][0]["text"] == "Replacement CSA?"


def test_cross_section_assignment_rejected(client: TestClient, db: Session, teacher, student_a, student_b):
    admin = _admin(db)
    csa = make_course(db, teacher, "CSA3")
    login(client, admin.email)
    offering_a, offering_b = _structure(client, csa.id)
    client.post(f"/api/admin/offerings/{offering_a}/teachers/{teacher.id}", headers=_csrf(client))
    db.add(StudentCourseEnrollment(course_id=csa.id, student_id=student_a.id, offering_id=offering_a, status=EnrollmentStatus.ACTIVE.value))
    db.add(StudentCourseEnrollment(course_id=csa.id, student_id=student_b.id, offering_id=offering_b, status=EnrollmentStatus.ACTIVE.value))
    db.commit()
    headers = _login_headers(client, teacher.email)
    q = client.post("/api/teacher/questions", json=_question_payload("Section scoped?", csa.id), headers=headers).json()
    exam = client.post(
        "/api/teacher/exams",
        json={"title": "Section A only", "duration_minutes": 10, "course_id": csa.id, "offering_id": offering_a, "question_ids": [q["id"]]},
        headers=headers,
    ).json()
    denied = client.post(
        f"/api/teacher/exams/{exam['id']}/assign",
        json={"student_ids": [student_b.id], "assignment_policy": "SELECTED"},
        headers=headers,
    )
    assert denied.status_code == 400
    ok = client.post(
        f"/api/teacher/exams/{exam['id']}/assign",
        json={"student_ids": [student_a.id], "assignment_policy": "SELECTED"},
        headers=headers,
    )
    assert ok.status_code == 200
