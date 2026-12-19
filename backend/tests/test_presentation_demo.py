from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password, utcnow
from app.models.entities import BehaviorEvent, Course, CourseOffering, Exam, ExamAttempt, QuestionBankQuestion, StudentCourseEnrollment, User
from app.models.enums import EnrollmentStatus, UserRole
from app.scripts.seed_presentation_demo import apply_presentation_demo
from app.services.grading import grade_attempt
from tests.conftest import login
from tests.test_admin_assignment import _admin, _csrf


def _seed(db: Session, tmp_path: Path):
    _admin(db)
    creds = tmp_path / "demo_credentials.txt"
    return apply_presentation_demo(db, creds, dry_run=False), creds


def _password(creds: Path, email: str) -> str:
    for line in creds.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[1] == email:
            return parts[2]
    raise AssertionError(email)


def test_presentation_seed_counts_and_isolation(client: TestClient, db: Session, tmp_path: Path, unchanged_legacy_mail_log):
    assert db.query(User).filter(User.role == UserRole.ADMIN.value).one_or_none() is None
    summary, creds = _seed(db, tmp_path)
    assert db.query(User).filter(User.role == UserRole.ADMIN.value).count() == 1
    teachers = db.query(User).filter(User.role == UserRole.TEACHER.value, User.email.like("%@demo.example")).all()
    students = db.query(User).filter(User.role == UserRole.STUDENT.value, User.email.like("%@demo.example")).all()
    assert len(teachers) == 5
    assert len(students) == 20
    codes = {row.code for row in db.query(Course).all() if row.code.startswith("24M11CA")}
    assert codes == {"24M11CA111", "24M11CA112", "24M11CA113", "24M11CA114", "24M11CA115"}
    assert db.query(CourseOffering).count() == 5
    assert db.query(QuestionBankQuestion).count() == 50
    assert db.query(Exam).count() == 10
    assert db.query(ExamAttempt).filter(ExamAttempt.status == "SUBMITTED").count() == 20
    teacher = db.query(User).filter(User.email == "teacher01@demo.example").one()
    login(client, teacher.email, _password(creds, teacher.email))
    roster = client.get("/api/teacher/students").json()
    assert len(roster) == 4
    apply_presentation_demo(db, creds, dry_run=False)
    assert db.query(User).filter(User.email.like("%@demo.example")).count() == 25
    assert db.query(ExamAttempt).filter(ExamAttempt.status == "SUBMITTED").count() == 20
    assert summary.created["teachers"] == 5


def test_seed_scores_match_answers_and_release_rules(client: TestClient, db: Session, tmp_path: Path):
    _, creds = _seed(db, tmp_path)
    for attempt in db.query(ExamAttempt).all():
        obtained, total = grade_attempt(db, attempt)
        assert attempt.obtained_marks == obtained
        assert attempt.total_marks == total == 10
        duration = (attempt.submitted_at - attempt.started_at).total_seconds()
        assert 6 * 60 - 1 <= duration <= 16 * 60
    student = db.query(User).filter(User.email == "student01@demo.example").one()
    login(client, student.email, _password(creds, student.email))
    results = client.get("/api/student/results").json()
    released = [row for row in results if row["results_released"]]
    assert released
    assert all(row["obtained_marks"] is not None for row in released)
    hidden_student = db.query(User).filter(User.email == "student17@demo.example").one()
    login(client, hidden_student.email, _password(creds, hidden_student.email))
    hidden = client.get("/api/student/results").json()
    assert hidden
    assert all(row["obtained_marks"] is None for row in hidden)
    assert all(row["results_released"] is False for row in hidden)


def test_teacher_can_remove_enrollment_without_deleting_history(client: TestClient, db: Session, tmp_path: Path):
    _, creds = _seed(db, tmp_path)
    teacher = db.query(User).filter(User.email == "teacher01@demo.example").one()
    student = db.query(User).filter(User.email == "student01@demo.example").one()
    other_teacher = db.query(User).filter(User.email == "teacher02@demo.example").one()
    enrollment = (
        db.query(StudentCourseEnrollment)
        .filter(StudentCourseEnrollment.student_id == student.id, StudentCourseEnrollment.status == EnrollmentStatus.ACTIVE.value)
        .one()
    )
    upcoming = db.query(Exam).filter(Exam.title.contains("Upcoming"), Exam.teacher_id == teacher.id).one()
    upcoming.availability_start_at = utcnow() - timedelta(minutes=1)
    upcoming.availability_end_at = utcnow() + timedelta(days=1)
    db.commit()
    login(client, student.email, _password(creds, student.email))
    before = client.get("/api/student/exams").json()
    assert any(row["exam_id"] == upcoming.id and row["can_start"] for row in before)
    login(client, other_teacher.email, _password(creds, other_teacher.email))
    denied = client.post(
        f"/api/teacher/offerings/{enrollment.offering_id}/enrollments/{student.id}/deactivate",
        headers=_csrf(client),
    )
    assert denied.status_code == 403
    login(client, teacher.email, _password(creds, teacher.email))
    removed = client.post(
        f"/api/teacher/offerings/{enrollment.offering_id}/enrollments/{student.id}/deactivate",
        headers=_csrf(client),
    )
    assert removed.status_code == 200, removed.text
    db.refresh(student)
    db.refresh(enrollment)
    assert student.is_active is True
    assert enrollment.status == EnrollmentStatus.INACTIVE.value
    assert db.query(ExamAttempt).filter(ExamAttempt.student_id == student.id).count() >= 1
    login(client, student.email, _password(creds, student.email))
    after = client.get("/api/student/exams").json()
    assert all(not (row["exam_id"] == upcoming.id and row["can_start"]) for row in after)
    blocked = client.post(f"/api/student/exams/{upcoming.id}/start", headers=_csrf(client))
    assert blocked.status_code == 403
    login(client, teacher.email, _password(creds, teacher.email))
    again = client.post(
        "/api/teacher/students/enroll-existing",
        json={"email": student.email, "offering_ids": [enrollment.offering_id]},
        headers=_csrf(client),
    )
    assert again.status_code == 200, again.text
    db.refresh(enrollment)
    assert enrollment.status == EnrollmentStatus.ACTIVE.value
    assert db.query(StudentCourseEnrollment).filter(StudentCourseEnrollment.student_id == student.id).count() == 1


def test_synthetic_telemetry_is_labeled_and_counted_separately(client: TestClient, db: Session, tmp_path: Path):
    _, creds = _seed(db, tmp_path)
    hidden = db.query(BehaviorEvent).filter(BehaviorEvent.event_type == "DOCUMENT_HIDDEN").count()
    blur = db.query(BehaviorEvent).filter(BehaviorEvent.event_type == "WINDOW_BLUR").count()
    assert hidden > 0
    assert blur > 0
    teacher = db.query(User).filter(User.email == "teacher01@demo.example").one()
    student = db.query(User).filter(User.email == "student03@demo.example").one()
    attempt = db.query(ExamAttempt).filter(ExamAttempt.student_id == student.id).one()
    login(client, teacher.email, _password(creds, teacher.email))
    detail = client.get(f"/api/teacher/attempts/{attempt.id}").json()
    assert detail["telemetry_origin"] == "demo_synthetic"
    assert detail["synthetic_event_count"] > 0
    assert detail["event_counts"]["DOCUMENT_HIDDEN"] != detail["event_counts"].get("WINDOW_BLUR", 0)


def test_production_seed_is_refused(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    from app.scripts.seed_presentation_demo import _refuse_production

    try:
        _refuse_production()
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("production seed must exit")


def test_existing_administrator_password_is_unchanged(db: Session, tmp_path: Path):
    admin = User(
        full_name="Keep Admin",
        email="keep.admin@example.com",
        password_hash=hash_password("KeepAdmin9"),
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    original = admin.password_hash
    apply_presentation_demo(db, tmp_path / "creds.txt", dry_run=False)
    db.refresh(admin)
    assert admin.password_hash == original
    assert admin.is_active is True
    assert admin.email == "keep.admin@example.com"
