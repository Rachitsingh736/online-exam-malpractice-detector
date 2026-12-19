from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Course, TeacherCourseMembership, User
from app.models.enums import UserRole
from tests.conftest import login


def _csrf(client: TestClient) -> dict:
    return {"X-CSRF-Token": client.cookies.get("csrf_token") or ""}


def _admin(db: Session) -> User:
    from app.core.security import hash_password

    user = User(
        full_name="Admin",
        email="admin@example.com",
        password_hash=hash_password("Password123!"),
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _course(db: Session, code: str = "ML", title: str = "Machine Learning") -> Course:
    course = Course(code=code, title=title, status="ACTIVE")
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


def test_admin_invite_is_pending_and_token_is_single_use(client: TestClient, db: Session, unchanged_legacy_mail_log):
    admin = _admin(db)
    login(client, admin.email)
    created = client.post(
        "/api/admin/teachers",
        data={"full_name": "New Teacher", "email": "new.teacher@example.com"},
        headers=_csrf(client),
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["activation_status"] == "PENDING"
    assert body["is_active"] is False
    assert body["email_sent"] is True
    assert body["latest_email"]["status"] == "ACCEPTED_FOR_DELIVERY"
    assert "no email" in body["delivery"].lower()
    token = body["activation_path"].split("token=", 1)[1]
    assert "token" not in str(body.get("courses", ""))
    listed = client.get("/api/admin/teachers").json()
    row = next(item for item in listed if item["email"] == "new.teacher@example.com")
    assert row["activation_status"] == "PENDING"
    assert token not in str(row)

    weak = client.post("/api/auth/activate", json={"token": token, "new_password": "password"})
    assert weak.status_code == 400
    first = client.post("/api/auth/activate", json={"token": token, "new_password": "ChosenByTeacher1"})
    assert first.status_code == 200, first.text
    second = client.post("/api/auth/activate", json={"token": token, "new_password": "ChosenByTeacher1"})
    assert second.status_code == 400
    login(client, "new.teacher@example.com", "ChosenByTeacher1")
    assert client.get("/api/auth/me").json()["role"] == "TEACHER"


def test_reissue_invalidates_previous_activation_link(client: TestClient, db: Session):
    admin = _admin(db)
    login(client, admin.email)
    created = client.post(
        "/api/admin/teachers",
        data={"full_name": "Reissue Teacher", "email": "reissue@example.com"},
        headers=_csrf(client),
    ).json()
    first = created["activation_path"].split("token=", 1)[1]
    again = client.post(f"/api/admin/teachers/{created['id']}/activation", headers=_csrf(client))
    assert again.status_code == 200, again.text
    second = again.json()["activation_path"].split("token=", 1)[1]
    assert first != second
    assert client.post("/api/auth/activate", json={"token": first, "new_password": "ChosenByTeacher1"}).status_code == 400
    assert client.post("/api/auth/activate", json={"token": second, "new_password": "ChosenByTeacher1"}).status_code == 200


def test_assign_ml_persists_and_duplicate_does_not_insert(client: TestClient, db: Session, teacher):
    admin = _admin(db)
    course = _course(db)
    login(client, admin.email)
    first = client.post(f"/api/admin/teachers/{teacher.id}/courses/{course.id}", headers=_csrf(client))
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "assigned"
    assert first.json()["course_code"] == "ML"
    second = client.post(f"/api/admin/teachers/{teacher.id}/courses/{course.id}", headers=_csrf(client))
    assert second.status_code == 200
    assert second.json()["status"] == "already_assigned"
    rows = (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.teacher_id == teacher.id, TeacherCourseMembership.course_id == course.id)
        .all()
    )
    assert len(rows) == 1
    assert rows[0].status == "ACTIVE"
    login(client, teacher.email)
    visible = client.get("/api/teacher/courses").json()
    assert [row["code"] for row in visible] == ["ML"]


def test_unassigned_teacher_sees_empty_course_list(client: TestClient, teacher):
    login(client, teacher.email)
    assert client.get("/api/teacher/courses").json() == []


def test_student_and_teacher_cannot_assign_courses(client: TestClient, db: Session, teacher, student_a):
    course = _course(db)
    login(client, student_a.email)
    denied = client.post(f"/api/admin/teachers/{teacher.id}/courses/{course.id}", headers=_csrf(client))
    assert denied.status_code == 403
    login(client, teacher.email)
    denied = client.post(f"/api/admin/teachers/{teacher.id}/courses/{course.id}", headers=_csrf(client))
    assert denied.status_code == 403
    assert (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.teacher_id == teacher.id, TeacherCourseMembership.course_id == course.id)
        .count()
        == 0
    )


def test_ml_lab_returns_existing_artifact_without_training(client: TestClient, teacher):
    metrics = settings.artifacts_path / "metrics.json"
    metrics.parent.mkdir(parents=True, exist_ok=True)
    metrics.write_text('{"selected_classifier":"RF","data_origin":"SYNTHETIC_RULES","validation":{"selected":{"f1":0.5}}}', encoding="utf-8")
    try:
        login(client, teacher.email)
        insights = client.get("/api/teacher/ml-insights")
        assert insights.status_code == 200, insights.text
        body = insights.json()
        assert body["available"] is True
        assert body["report"]["selected_classifier"] == "RF"
        assert "not real-world" in body["disclaimer"]
    finally:
        metrics.unlink(missing_ok=True)


def test_suite_uses_isolated_database():
    assert settings.database_url.endswith("test.db")
