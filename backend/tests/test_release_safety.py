from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.ml.predict import load_active_artifact
from app.models.entities import StudentCourseEnrollment, User
from app.scripts.seed_demo import seed
from app.scripts.seed_presentation_demo import apply_presentation_demo
from tests.test_admin_assignment import _admin


def test_local_mail_never_served(client):
    assert client.get("/api/auth/dev-outbox").status_code == 404


def test_production_rejects_local_development_defaults():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", cookie_secure=False)


def test_browser_fixtures_refuse_non_test_db(monkeypatch):
    monkeypatch.setattr(settings, "environment", "test")
    monkeypatch.setenv("EXAM_E2E_PASSWORD", "isolated-test-fixture-only")
    with pytest.raises(SystemExit):
        seed()


def test_optional_shared_student_cohort(db, tmp_path: Path):
    _admin(db)
    path = tmp_path / "credentials.txt"
    summary = apply_presentation_demo(db, path, False, shared_cohort=True)
    assert summary.created["students"] == 24
    assert summary.created["enrollments"] == 40
    assert path.stat().st_mode & 0o077 == 0
    for i in range(21, 25):
        student = db.query(User).filter_by(email=f"student{i}@demo.example").one()
        assert db.query(StudentCourseEnrollment).filter_by(student_id=student.id).count() == 5


def test_retraining_reloads_an_artifact_at_the_same_path(tmp_path):
    import joblib
    path = tmp_path / "model.joblib"
    joblib.dump({"version": 1}, path)
    assert load_active_artifact(tmp_path)["version"] == 1
    joblib.dump({"version": 2000}, path)
    assert load_active_artifact(tmp_path)["version"] == 2000


def test_unreadable_optional_model_cannot_block_grading(client, teacher, student_a, db, monkeypatch, tmp_path):
    from app.models.entities import ExamAttempt, MlAttemptResult
    from tests.conftest import login
    from tests.test_shuffle import publish_exam

    monkeypatch.setattr(settings, "artifacts_dir", str(tmp_path))
    monkeypatch.setenv("ML_ALLOW_DISK_ARTIFACTS", "1")
    (tmp_path / "model.joblib").write_bytes(b"")
    exam = publish_exam(client, teacher, [student_a], n_questions=2)
    login(client, student_a.email)
    headers = {"X-CSRF-Token": client.cookies.get("csrf_token")}
    attempt = client.post(f"/api/student/exams/{exam['id']}/start", headers=headers).json()
    ref = attempt["attempt_ref"]
    response = client.post(f"/api/student/attempts/{ref}/submit", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "SUBMITTED"
    record = db.query(ExamAttempt).filter_by(public_ref=ref).one()
    assert record.obtained_marks == 0 and record.total_marks > 0
    result = db.query(MlAttemptResult).filter_by(attempt_id=record.id).one()
    assert result.scoring_status == "FAILED"
    assert result.score is None and result.review_flag is None


def test_demo_training_refuses_external_environments(monkeypatch):
    from app.scripts.train_demo import main

    monkeypatch.setattr(settings, "environment", "staging")
    with pytest.raises(SystemExit):
        main()


def test_account_mail_escapes_display_names():
    from app.services.email_outbox import _render

    _, plain, html = _render("ACTIVATE", "A & <B>", "https://example.org/activate")
    assert "A & <B>" in plain
    assert "A &amp; &lt;B&gt;" in html
