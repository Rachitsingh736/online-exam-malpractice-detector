from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import utcnow
from app.models.entities import ActionToken, EmailOperation, Exam, User
from app.services.email_outbox import ensure_link_base
from app.services.email_provider import AzureEmailProvider, OutboundEmail, _test_provider
from fastapi import HTTPException
from tests.conftest import login
from tests.test_admin_assignment import _admin, _csrf


def test_missing_azure_configuration_does_not_call_the_network(monkeypatch):
    monkeypatch.setattr(settings, "email_provider", "azure")
    monkeypatch.setattr(settings, "azure_communication_connection_string", "")
    monkeypatch.setattr(settings, "azure_email_sender", "")
    result = AzureEmailProvider().send(OutboundEmail("person@example.com", "Hello", "plain", "<p>plain</p>"))
    assert result.status == "FAILED"
    assert "not configured" in result.detail


def test_mocked_azure_success_is_accepted_not_delivered(monkeypatch):
    captured = {}

    class Poller:
        def result(self, timeout=None):
            return {"id": "acs-1", "status": "Succeeded"}

    class Client:
        def begin_send(self, message, **kwargs):
            captured["message"] = message
            return Poller()

    monkeypatch.setattr(settings, "azure_communication_connection_string", "endpoint=https://example.test/;accesskey=fake")
    monkeypatch.setattr(settings, "azure_email_sender", "DoNotReply@example.test")
    monkeypatch.setattr("azure.communication.email.EmailClient.from_connection_string", lambda value: Client())
    result = AzureEmailProvider().send(OutboundEmail("person@example.com", "Activate", "Open the link", "<p>Open</p>"))
    assert result.status == "ACCEPTED_FOR_DELIVERY"
    assert result.status != "DELIVERED"
    assert captured["message"]["senderAddress"] == "DoNotReply@example.test"
    assert captured["message"]["recipients"]["to"][0]["address"] == "person@example.com"
    assert captured["message"]["content"]["plainText"] == "Open the link"
    assert captured["message"]["content"]["html"] == "<p>Open</p>"


def test_mocked_azure_failure(monkeypatch):
    class Poller:
        def result(self, timeout=None):
            return {"id": "acs-2", "status": "Failed", "error": {"message": "recipient rejected"}}

    class Client:
        def begin_send(self, message, **kwargs):
            return Poller()

    monkeypatch.setattr(settings, "azure_communication_connection_string", "endpoint=https://example.test/;accesskey=fake")
    monkeypatch.setattr(settings, "azure_email_sender", "DoNotReply@example.test")
    monkeypatch.setattr("azure.communication.email.EmailClient.from_connection_string", lambda value: Client())
    result = AzureEmailProvider().send(OutboundEmail("person@example.com", "Activate", "plain", "<p>plain</p>"))
    assert result.status == "FAILED"
    assert "rejected" in result.detail


def test_teacher_invitation_is_tracked_and_duplicate_is_rejected(client: TestClient, db: Session):
    _test_provider.sent.clear()
    admin = _admin(db)
    exams_before = db.query(Exam).count()
    login(client, admin.email)
    created = client.post(
        "/api/admin/teachers",
        data={"full_name": "New Teacher", "email": "invite@example.com"},
        headers=_csrf(client),
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["latest_email"]["status"] == "ACCEPTED_FOR_DELIVERY"
    assert "token=" in body["activation_path"]
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "invite@example.com").count() == 1
    assert _test_provider.sent[-1].to == "invite@example.com"
    assert "password" not in _test_provider.sent[-1].plain_text.lower() or "never contains a password" in _test_provider.sent[-1].plain_text
    duplicate = client.post(
        "/api/admin/teachers",
        data={"full_name": "New Teacher", "email": "invite@example.com"},
        headers=_csrf(client),
    )
    assert duplicate.status_code == 409
    assert db.query(Exam).count() == exams_before


def test_activation_expires_and_cannot_be_reused(client: TestClient, db: Session):
    admin = _admin(db)
    login(client, admin.email)
    created = client.post(
        "/api/admin/teachers",
        data={"full_name": "Expiry Teacher", "email": "expiry@example.com"},
        headers=_csrf(client),
    ).json()
    token = created["activation_path"].split("token=", 1)[1]
    row = db.query(ActionToken).filter(ActionToken.purpose == "ACTIVATE").one()
    row.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert client.post("/api/auth/activate", json={"token": token, "new_password": "ChosenByTeacher1"}).status_code == 400


def test_student_cannot_invite_teacher(client: TestClient, student_a):
    login(client, student_a.email)
    denied = client.post(
        "/api/admin/teachers",
        data={"full_name": "Nope", "email": "nope@example.com"},
        headers=_csrf(client),
    )
    assert denied.status_code == 403


def test_resend_is_rate_limited_and_replaces_the_token(client: TestClient, db: Session, monkeypatch):
    monkeypatch.setattr(settings, "email_resend_max", 2)
    admin = _admin(db)
    login(client, admin.email)
    created = client.post(
        "/api/admin/teachers",
        data={"full_name": "Retry Teacher", "email": "retry@example.com"},
        headers=_csrf(client),
    ).json()
    first = created["activation_path"].split("token=", 1)[1]
    again = client.post(f"/api/admin/teachers/{created['id']}/activation", headers=_csrf(client))
    assert again.status_code == 200, again.text
    second = again.json()["activation_path"].split("token=", 1)[1]
    assert first != second
    limited = client.post(f"/api/admin/teachers/{created['id']}/activation", headers=_csrf(client))
    assert limited.status_code == 429
    assert client.post("/api/auth/activate", json={"token": first, "new_password": "ChosenByTeacher1"}).status_code == 400
    assert client.post("/api/auth/activate", json={"token": second, "new_password": "ChosenByTeacher1"}).status_code == 200


def test_bulk_import_sends_only_after_confirm(client: TestClient, db: Session, teacher, student_a):
    from tests.test_upgrade import make_course

    course = make_course(db, teacher, "DBMS")
    login(client, teacher.email)
    csv_body = (
        "full_name,email,enrollment_number,batch,semester\n"
        f"Student A,{student_a.email},ENRA,2026,3\n"
        "New Student,bulk.new@example.com,ENRB,2026,3\n"
    ).encode()
    preview = client.post(
        "/api/teacher/students/import/preview",
        data={"course_id": course.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_csrf(client),
    )
    assert preview.status_code == 200
    assert db.query(EmailOperation).count() == 0
    assert db.query(User).filter(User.email == "bulk.new@example.com").count() == 0
    confirm = client.post(
        "/api/teacher/students/import/confirm",
        data={"course_id": course.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_csrf(client),
    )
    assert confirm.status_code == 200, confirm.text
    summary = confirm.json()["email_summary"]
    assert summary["accepted"] == 1
    assert summary["skipped"] == 1
    assert db.query(User).filter(User.email == "bulk.new@example.com").count() == 1


def test_password_reset_is_generic_and_single_use(client: TestClient, db: Session, teacher):
    _test_provider.sent.clear()
    login(client, teacher.email)
    known = client.post("/api/auth/forgot", json={"email": teacher.email})
    unknown = client.post("/api/auth/forgot", json={"email": "missing@example.com"})
    assert known.status_code == 200
    assert known.json()["message"] == unknown.json()["message"]
    assert db.query(EmailOperation).filter(EmailOperation.purpose == "RESET", EmailOperation.recipient == teacher.email).count() == 1
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "missing@example.com").count() == 0
    token = _test_provider.sent[-1].plain_text.split("token=", 1)[1].split()[0]
    reset = client.post("/api/auth/reset", json={"token": token, "new_password": "ResetPassword1"})
    assert reset.status_code == 200, reset.text
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/reset", json={"token": token, "new_password": "ResetPassword1"}).status_code == 400
    login(client, teacher.email, "ResetPassword1")


def test_pending_student_joins_another_course_without_another_email(client: TestClient, db: Session, teacher):
    from tests.test_upgrade import make_course

    first = make_course(db, teacher, "DS")
    second = make_course(db, teacher, "ML")
    login(client, teacher.email)
    created = client.post(
        "/api/teacher/students",
        json={"full_name": "Shared Student", "email": "shared@example.com", "course_ids": [first.id]},
        headers=_csrf(client),
    )
    assert created.status_code == 200, created.text
    again = client.post(
        "/api/teacher/students/enroll-existing",
        json={"email": "shared@example.com", "course_ids": [second.id]},
        headers=_csrf(client),
    )
    assert again.status_code == 200, again.text
    assert again.json()["activation"] == "already_pending"
    assert db.query(EmailOperation).filter(EmailOperation.recipient == "shared@example.com").count() == 1


def test_import_keeps_enrollment_when_email_fails(client: TestClient, db: Session, teacher, monkeypatch):
    from app.models.entities import StudentCourseEnrollment
    from tests.test_upgrade import make_course

    def fail_send(*args, **kwargs):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr("app.services.email_outbox.queue_account_email", fail_send)
    course = make_course(db, teacher, "JAVA")
    login(client, teacher.email)
    csv_body = b"full_name,email,enrollment_number,batch,semester\nKept Student,kept@example.com,ENRK,2026,3\n"
    confirm = client.post(
        "/api/teacher/students/import/confirm",
        data={"course_id": course.id},
        files={"file": ("roster.csv", csv_body, "text/csv")},
        headers=_csrf(client),
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["email_summary"]["failed"] == 1
    student = db.query(User).filter(User.email == "kept@example.com").one()
    assert db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.student_id == student.id).count() == 1


def test_production_rejects_localhost_links(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "frontend_base_url", "http://127.0.0.1:5173")
    try:
        ensure_link_base()
        assert False, "localhost should be rejected"
    except HTTPException as exc:
        assert exc.status_code == 400
