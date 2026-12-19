from fastapi.testclient import TestClient

from tests.conftest import login


def test_wrong_credentials(client: TestClient, teacher):
    client.get("/api/auth/csrf")
    csrf = client.cookies.get("csrf_token")
    res = client.post(
        "/api/auth/login",
        json={"email": teacher.email, "password": "wrongpass1"},
        headers={"X-CSRF-Token": csrf or ""},
    )
    assert res.status_code == 401


def test_teacher_and_student_login(client: TestClient, teacher, student_a):
    login(client, teacher.email)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "TEACHER"


def test_student_denied_teacher_api(client: TestClient, student_a):
    login(client, student_a.email)
    res = client.get("/api/teacher/dashboard")
    assert res.status_code == 403


def test_logout_revokes(client: TestClient, teacher):
    login(client, teacher.email)
    csrf = client.cookies.get("csrf_token")
    res = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf or ""})
    assert res.status_code == 200
    me = client.get("/api/auth/me")
    assert me.status_code == 401


def test_csrf_required(client: TestClient, teacher):
    login(client, teacher.email)
    res = client.post(
        "/api/teacher/questions",
        json={
            "text": "CSRF check?",
            "marks": 1,
            "options": [
                {"text": "a", "is_correct": True},
                {"text": "b", "is_correct": False},
                {"text": "c", "is_correct": False},
                {"text": "d", "is_correct": False},
            ],
        },
    )
    assert res.status_code == 403


def test_activation_token_is_single_use(client: TestClient, db):
    from app.models.entities import User
    from app.models.enums import UserRole
    from app.services.account_tokens import issue_token
    from app.core.security import hash_password

    user = User(
        full_name="New Teacher",
        email="new.teacher@example.com",
        password_hash=hash_password("placeholder-secret"),
        role=UserRole.TEACHER.value,
        is_active=False,
        must_change_password=True,
    )
    db.add(user)
    db.commit()
    raw = issue_token(db, user, "ACTIVATE", hours=1)
    db.commit()
    body = {"token": raw, "new_password": "ChosenByTeacher1"}
    assert client.post("/api/auth/activate", json=body).status_code == 200
    assert client.post("/api/auth/activate", json=body).status_code == 400
    login(client, user.email, "ChosenByTeacher1")
    assert client.get("/api/auth/me").json()["role"] == "TEACHER"
