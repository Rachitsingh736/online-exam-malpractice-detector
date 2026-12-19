from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.entities import ActionToken, Course, Exam, TeacherCourseMembership, User
from app.models.enums import UserRole
from app.services.account_tokens import issue_token
from tests.conftest import login
from tests.test_admin_assignment import _admin, _course, _csrf


def _pending(db: Session, email: str = "pending.instructor@example.com") -> User:
    user = User(
        full_name="Pending Instructor",
        email=email,
        password_hash=hash_password("placeholder-secret"),
        role=UserRole.TEACHER.value,
        is_active=False,
        must_change_password=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_admin_deletes_pending_teacher_without_academic_records(client: TestClient, db: Session, teacher, student_a):
    admin = _admin(db)
    course = _course(db, "DBMS", "Database Management Systems")
    pending = _pending(db)
    db.add(TeacherCourseMembership(course_id=course.id, teacher_id=pending.id, status="REVOKED"))
    issue_token(db, pending, "ACTIVATE", hours=1)
    db.commit()
    other_teachers = db.query(User).filter(User.role == UserRole.TEACHER.value).count()
    exams_before = db.query(Exam).count()
    login(client, admin.email)
    removed = client.delete(f"/api/admin/teachers/{pending.id}", headers=_csrf(client))
    assert removed.status_code == 200, removed.text
    assert removed.json()["status"] == "deleted"
    db.expire_all()
    assert db.get(User, pending.id) is None
    assert db.query(ActionToken).filter(ActionToken.user_id == pending.id).count() == 0
    assert db.query(TeacherCourseMembership).filter(TeacherCourseMembership.teacher_id == pending.id).count() == 0
    assert db.get(Course, course.id) is not None
    assert db.get(User, teacher.id) is not None
    assert db.get(User, student_a.id) is not None
    assert db.query(User).filter(User.role == UserRole.TEACHER.value).count() == other_teachers - 1
    assert db.query(Exam).count() == exams_before


def test_teacher_with_exam_is_deactivated_not_deleted(client: TestClient, db: Session, teacher):
    admin = _admin(db)
    course = _course(db)
    db.add(TeacherCourseMembership(course_id=course.id, teacher_id=teacher.id, status="ACTIVE"))
    exam = Exam(teacher_id=teacher.id, course_id=course.id, title="Historical quiz", duration_minutes=20)
    db.add(exam)
    db.commit()
    login(client, admin.email)
    denied = client.delete(f"/api/admin/teachers/{teacher.id}", headers=_csrf(client))
    assert denied.status_code == 409
    assert "not deleted" in denied.json()["detail"]
    db.expire_all()
    assert db.get(User, teacher.id) is not None
    assert db.get(Exam, exam.id).title == "Historical quiz"
    deactivated = client.post(f"/api/admin/teachers/{teacher.id}/deactivate", headers=_csrf(client))
    assert deactivated.status_code == 200, deactivated.text
    db.expire_all()
    kept = db.get(User, teacher.id)
    assert kept is not None and kept.is_active is False
    assert db.get(Exam, exam.id) is not None
    membership = db.query(TeacherCourseMembership).filter(TeacherCourseMembership.teacher_id == teacher.id).one()
    assert membership.status == "REVOKED"
    assert db.get(Course, course.id).title == "Machine Learning"


def test_non_admin_cannot_delete_teacher(client: TestClient, db: Session, teacher, student_a):
    login(client, student_a.email)
    assert client.delete(f"/api/admin/teachers/{teacher.id}", headers=_csrf(client)).status_code == 403
    login(client, teacher.email)
    assert client.delete(f"/api/admin/teachers/{teacher.id}", headers=_csrf(client)).status_code == 403
    db.expire_all()
    assert db.get(User, teacher.id) is not None


def test_admin_can_edit_teacher_email(client: TestClient, db: Session, teacher):
    admin = _admin(db)
    login(client, admin.email)
    updated = client.patch(
        f"/api/admin/teachers/{teacher.id}",
        json={"full_name": "Corrected Name", "email": "corrected@example.com"},
        headers=_csrf(client),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["email"] == "corrected@example.com"
    conflict = client.patch(
        f"/api/admin/teachers/{teacher.id}",
        json={"full_name": "Corrected Name", "email": admin.email},
        headers=_csrf(client),
    )
    assert conflict.status_code == 409
