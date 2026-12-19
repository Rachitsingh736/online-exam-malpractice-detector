from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password, utcnow
from app.models.entities import ActionToken, EmailOperation, ExamAttempt, StudentCourseEnrollment, StudentProfile, User
from app.models.enums import UserRole
from tests.conftest import login
from tests.test_admin_assignment import _csrf
from tests.test_questions_exams import valid_question
from tests.test_upgrade import make_course


def _teacher(db: Session, email: str, name: str) -> User:
    user = User(full_name=name, email=email, password_hash=hash_password("Password123!"), role=UserRole.TEACHER.value, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_rahul_is_one_account_across_five_teachers(client: TestClient, db: Session):
    teachers = [_teacher(db, f"t{i}@example.com", f"Teacher {i}") for i in range(1, 6)]
    courses = [make_course(db, teacher, code) for teacher, code in zip(teachers, ["DS", "DBMS", "JAVA", "ML", "CSA"])]
    payload = {"full_name": "Rahul Kumar", "email": "rahul@example.com", "enrollment_number": "MCA2026001"}
    login(client, teachers[0].email)
    first = client.post("/api/teacher/students", json={**payload, "course_ids": [courses[0].id]}, headers=_csrf(client))
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True
    user_id = first.json()["user_id"]
    for teacher, course in zip(teachers[1:], courses[1:]):
        login(client, teacher.email)
        again = client.post("/api/teacher/students", json={**payload, "course_ids": [course.id]}, headers=_csrf(client))
        assert again.status_code == 200, again.text
        assert again.json()["created"] is False
        assert again.json()["user_id"] == user_id
        assert again.json()["activation"] == "already_pending"
    assert db.query(User).filter(User.email == "rahul@example.com").count() == 1
    assert db.query(StudentProfile).filter(StudentProfile.user_id == user_id).count() == 1
    assert db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.student_id == user_id).count() == 5
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "rahul@example.com").count() == 1
    login(client, teachers[1].email)
    removed = client.post(f"/api/teacher/courses/{courses[1].id}/enrollments/{user_id}/deactivate", headers=_csrf(client))
    assert removed.status_code == 200, removed.text
    assert db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.student_id == user_id, StudentCourseEnrollment.status == "ACTIVE").count() == 4
    login(client, teachers[1].email)
    readd = client.post(
        "/api/teacher/students/enroll-existing",
        json={"email": "rahul@example.com", "course_ids": [courses[1].id]},
        headers=_csrf(client),
    )
    assert readd.status_code == 200
    assert readd.json()["reactivated"] == 1
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "rahul@example.com").count() == 1
    login(client, teachers[2].email)
    denied = client.post(f"/api/teacher/courses/{courses[0].id}/enrollments/{user_id}/deactivate", headers=_csrf(client))
    assert denied.status_code == 403


def test_identity_conflicts_and_expired_invitation(client: TestClient, db: Session, teacher):
    course = make_course(db, teacher, "DS")
    other = make_course(db, teacher, "ML")
    login(client, teacher.email)
    created = client.post(
        "/api/teacher/students",
        json={"full_name": "Rahul Kumar", "email": "rahul@example.com", "enrollment_number": "MCA2026001", "course_ids": [course.id]},
        headers=_csrf(client),
    )
    assert created.status_code == 200
    conflict = client.post(
        "/api/teacher/students",
        json={"full_name": "Other", "email": "rahul@example.com", "enrollment_number": "OTHER1", "course_ids": [other.id]},
        headers=_csrf(client),
    )
    assert conflict.status_code == 409
    staff = client.post(
        "/api/teacher/students",
        json={"full_name": "Teacher Clone", "email": teacher.email, "course_ids": [other.id]},
        headers=_csrf(client),
    )
    assert staff.status_code == 409
    student = db.query(User).filter(User.email == "rahul@example.com").one()
    token = db.query(ActionToken).filter(ActionToken.user_id == student.id).one()
    token.expires_at = utcnow() - timedelta(hours=1)
    db.commit()
    again = client.post(
        "/api/teacher/students/enroll-existing",
        json={"email": "rahul@example.com", "course_ids": [other.id]},
        headers=_csrf(client),
    )
    assert again.status_code == 200, again.text
    assert again.json()["activation"] == "invitation_expired"
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "rahul@example.com").count() == 1


def test_csv_reuses_account_and_skips_second_invite(client: TestClient, db: Session, teacher):
    first = make_course(db, teacher, "DS")
    second = make_course(db, teacher, "ML")
    login(client, teacher.email)
    csv_body = b"full_name,email,enrollment_number,batch,semester\nRahul Kumar,rahul@example.com,MCA2026001,2026,1\n"
    confirm = client.post(
        "/api/teacher/students/import/confirm",
        data={"course_id": first.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_csrf(client),
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["created"] == 1
    again = client.post(
        "/api/teacher/students/import/confirm",
        data={"course_id": second.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_csrf(client),
    )
    assert again.status_code == 200, again.text
    assert again.json()["created"] == 0
    assert again.json()["enrolled"] == 1
    assert db.query(User).filter(User.email == "rahul@example.com").count() == 1
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "rahul@example.com").count() == 1


def test_multi_course_results_stay_independent(client: TestClient, db: Session, teacher, student_a):
    ds = make_course(db, teacher, "DS", student_a)
    ml = make_course(db, teacher, "ML", student_a)
    login(client, teacher.email)

    def publish(course, title):
        q = client.post("/api/teacher/questions", json=valid_question(course_id=course.id), headers=_csrf(client)).json()
        exam = client.post(
            "/api/teacher/exams",
            json={"title": title, "duration_minutes": 10, "question_ids": [q["id"]], "course_id": course.id},
            headers=_csrf(client),
        ).json()
        client.post(f"/api/teacher/exams/{exam['id']}/assign", json={"student_ids": [student_a.id]}, headers=_csrf(client))
        client.post(f"/api/teacher/exams/{exam['id']}/publish", json={}, headers=_csrf(client))
        return exam

    exam_ds = publish(ds, "DS Quiz")
    exam_ml = publish(ml, "ML Quiz")
    login(client, student_a.email)
    dash = client.get("/api/student/dashboard").json()
    assert dash["courses"] >= 2
    for exam in (exam_ds, exam_ml):
        attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=_csrf(client)).json()
        q0 = attempt["questions"][0]
        chosen = next(o for o in q0["options"] if o["text"] == "4")
        client.put(
            f"/api/student/attempts/{attempt['attempt_ref']}/answers/{q0['attempt_question_ref']}",
            json={"attempt_option_ref": chosen["attempt_option_ref"]},
            headers=_csrf(client),
        )
        client.post(f"/api/student/attempts/{attempt['attempt_ref']}/submit", headers=_csrf(client))
    login(client, teacher.email)
    client.post(f"/api/teacher/exams/{exam_ds['id']}/release-results", json={}, headers=_csrf(client))
    client.post(f"/api/teacher/exams/{exam_ml['id']}/release-results", json={}, headers=_csrf(client))
    login(client, student_a.email)
    rows = client.get("/api/student/results").json()
    titles = {row["exam_title"] for row in rows if row["results_released"]}
    assert "DS Quiz" in titles and "ML Quiz" in titles
    assert db.query(ExamAttempt).filter(ExamAttempt.student_id == student_a.id).count() == 2


def test_admin_can_retry_failed_student_invitation(client: TestClient, db: Session, teacher, monkeypatch):
    from tests.test_admin_assignment import _admin

    admin = _admin(db)
    course = make_course(db, teacher, "DS")
    login(client, teacher.email)
    created = client.post(
        "/api/teacher/students",
        json={"full_name": "Rahul Kumar", "email": "rahul@example.com", "course_ids": [course.id]},
        headers=_csrf(client),
    )
    assert created.status_code == 200
    op = db.query(EmailOperation).filter(EmailOperation.recipient == "rahul@example.com").one()
    op.status = "FAILED"
    db.commit()
    login(client, admin.email)
    rows = client.get("/api/admin/notifications").json()
    assert rows
    retried = client.post(f"/api/admin/notifications/{op.id}/retry", headers=_csrf(client))
    assert retried.status_code == 200, retried.text
    student = db.query(User).filter(User.email == "rahul@example.com").one()
    revoke = client.post(f"/api/admin/students/{student.id}/activation/revoke", headers=_csrf(client))
    assert revoke.status_code == 200


def test_email_normalization_and_lookup_mask(client: TestClient, db: Session, teacher):
    other = _teacher(db, "other@example.com", "Other")
    course = make_course(db, teacher, "DS")
    foreign = make_course(db, other, "ML")
    login(client, teacher.email)
    client.post(
        "/api/teacher/students",
        json={"full_name": "Rahul Kumar", "email": "  Rahul@Example.com ", "enrollment_number": " mca2026001 ", "course_ids": [course.id]},
        headers=_csrf(client),
    )
    assert db.query(User).filter(User.email == "rahul@example.com").count() == 1
    login(client, other.email)
    found = client.get("/api/teacher/students/identity", params={"email": "rahul@example.com", "offering_id": None})
    assert found.status_code == 200
    body = found.json()
    assert body["status"] == "match"
    assert "***" in body["student"]["email"]
    roster = client.get("/api/teacher/students").json()
    assert not any(row["email"] == "rahul@example.com" for row in roster)
