from __future__ import annotations

import os
import re
from pathlib import Path
from sqlalchemy.orm import Session
from app.core.config import BACKEND_ROOT, settings

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.entities import (
    Course,
    Exam,
    QuestionBankQuestion,
    StudentCourseEnrollment,
    StudentProfile,
    TeacherCourseMembership,
    User,
)
from app.models.enums import EnrollmentStatus, UserRole
from app.schemas.teacher import AssignStudentsIn, ExamCreate, OptionIn, QuestionCreate
from app.services import exam_service

DEMO_TEACHER = {
    "full_name": "Demo Teacher",
    "email": "teacher@demo.local",
}
DEMO_STUDENTS = [
    {"full_name": "Student A", "email": "student.a@demo.local"},
    {"full_name": "Student B", "email": "student.b@demo.local"},
    {"full_name": "Student C", "email": "student.c@demo.local"},
]

QUESTIONS = [
    ("Machine Learning", "Easy", "Which technique reduces dimensionality by finding orthogonal components of maximum variance?",
     ["K-Means", "PCA", "Random Forest", "SVM"], 1),
    ("Machine Learning", "Easy", "K-Means is primarily used for which task?",
     ["Classification with labels", "Unsupervised clustering", "Time-series forecasting", "Image captioning"], 1),
    ("Machine Learning", "Medium", "Which model is an ensemble of decision trees?",
     ["SVM", "Naive Bayes", "Random Forest", "Linear Regression"], 2),
    ("Machine Learning", "Medium", "SVM finds a decision boundary by maximizing the:",
     ["Within-cluster sum of squares", "Margin between classes", "Number of principal components", "Learning rate"], 1),
    ("Machine Learning", "Medium", "A suspicion score from a classifier trained on simulated labels should be treated as:",
     ["Proof of cheating", "A review recommendation only", "An automatic fail", "A biometric identity match"], 1),
    ("Machine Learning", "Hard", "Fitting a scaler on the full dataset before a train/test split causes:",
     ["Underfitting only", "Data leakage", "Better generalization guaranteed", "Lower variance always"], 1),
    ("Machine Learning", "Easy", "Which metric is especially important when false-positive flags harm students?",
     ["Training loss only", "Precision and false-positive rate", "Number of trees", "Kernel cache size"], 1),
    ("DBMS", "Easy", "Which SQL constraint prevents duplicate emails?",
     ["FOREIGN KEY", "UNIQUE", "CHECK", "DEFAULT"], 1),
    ("DBMS", "Easy", "A primary key must be:",
     ["Nullable and duplicated", "Unique and not null", "Always an integer", "Stored in Redis"], 1),
    ("DBMS", "Medium", "Freezing exam question text at publish time is an example of:",
     ["Deleting history", "Immutable snapshotting", "Client-side caching only", "Shuffling answers in the browser"], 1),
    ("DBMS", "Medium", "Which isolation concern is reduced by unique (exam_id, student_id) on attempts?",
     ["Duplicate concurrent starts", "Slow queries only", "Missing indexes on names", "CORS errors"], 0),
    ("DBMS", "Hard", "Storing a hash of a session token rather than the raw token helps if:",
     ["The database is leaked", "Passwords are stored in cookies", "CSRF is disabled", "SQLite is used"], 0),
    ("Computer Networks", "Easy", "HTTP cookies marked HttpOnly are inaccessible to:",
     ["The browser network stack", "JavaScript on the page", "The server", "TLS"], 1),
    ("Computer Networks", "Medium", "SameSite=Lax cookies are sent on:",
     ["All cross-site POST subrequests", "Top-level navigations and same-site requests", "WebSocket only", "Never"], 1),
    ("Computer Networks", "Easy", "A countdown timer in the browser is:",
     ["The authoritative exam deadline", "Indicative; the server enforces the deadline", "A cryptographic proof", "A ML feature"], 1),
    ("Computer Networks", "Medium", "Tab visibility events observe:",
     ["Other applications on the OS", "The exam document visibility state", "A second phone camera", "Keystroke contents"], 1),
    ("Computer Networks", "Hard", "Copy events in this prototype record:",
     ["Full clipboard text", "Occurrence only, never clipboard contents", "Other tabs' URLs", "Password manager secrets"], 1),
    ("Software Engineering", "Easy", "Role-based access control should be enforced:",
     ["Only in React routes", "On every backend endpoint", "Only for teachers", "In CSS"], 1),
    ("Software Engineering", "Medium", "Student APIs should identify selected options using:",
     ["Letters A/B/C/D only", "Original option IDs from the bank", "Opaque attempt-scoped option references", "Question numbers"], 2),
    ("Software Engineering", "Medium", "Refreshing an in-progress exam should:",
     ["Reshuffle questions", "Keep the saved permutation", "Delete answers", "Restart the timer"], 1),
    ("Software Engineering", "Hard", "Grading after option shuffling must compare:",
     ["Displayed letters", "Original frozen option identities", "Client-submitted scores", "Question display positions"], 1),
    ("Ethics", "Easy", "An unusual tab-switch count proves:",
     ["Cheating", "Nothing by itself; it may warrant review", "Network failure only", "Identity theft"], 1),
]


def get_or_create_user(db: Session, full_name: str, email: str, password: str, role: str) -> User:
    user = db.query(User).filter(User.email == email).one_or_none()
    if user:
        return user
    user = User(full_name=full_name, email=email, password_hash=hash_password(password), role=role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def seed() -> None:
    # Browser fixtures are restricted to the disposable Playwright database.
    filename = Path(settings.database_url.removeprefix("sqlite:///"))
    password = os.environ.get("EXAM_E2E_PASSWORD", "")
    if (settings.environment != "test" or settings.email_provider != "test"
            or not settings.database_url.startswith("sqlite:///")
            or filename.resolve().parent != (BACKEND_ROOT / "local").resolve()
            or not re.fullmatch(r"e2e-[a-f0-9]{16}\.db", filename.name) or filename.is_symlink()
            or len(password) < 24):
        raise SystemExit("Run the isolated Playwright suite. For a local walkthrough use seed_presentation_demo.")
    db = SessionLocal()
    try:
        teacher = get_or_create_user(db, DEMO_TEACHER["full_name"], DEMO_TEACHER["email"], password, UserRole.TEACHER.value)
        students = [
            get_or_create_user(db, item["full_name"], item["email"], password, UserRole.STUDENT.value)
            for item in DEMO_STUDENTS
        ]
        existing_count = db.query(QuestionBankQuestion).filter(QuestionBankQuestion.teacher_id == teacher.id).count()
        created_ids: list[str] = []
        if existing_count == 0:
            for topic, difficulty, text, options, correct in QUESTIONS:
                payload = QuestionCreate(
                    text=text,
                    topic=topic,
                    difficulty=difficulty,
                    marks=1,
                    options=[OptionIn(text=opt, is_correct=(i == correct)) for i, opt in enumerate(options)],
                )
                q = exam_service.create_question(db, teacher, payload)
                created_ids.append(q.id)
        else:
            created_ids = [
                q.id
                for q in db.query(QuestionBankQuestion)
                .filter(QuestionBankQuestion.teacher_id == teacher.id, QuestionBankQuestion.archived_at.is_(None))
                .all()
            ]
        exam = db.query(Exam).filter(Exam.teacher_id == teacher.id, Exam.title == "MCA ML Lab Demo Exam").one_or_none()
        if exam is None:
            exam_payload = ExamCreate(
                title="MCA ML Lab Demo Exam",
                instructions=(
                    "Answer every multiple-choice question. Question numbers and option letters are unique to your attempt "
                    "and will not change if you refresh. The interface records browser-observable events for academic review. "
                    "Unusual patterns are not proof of malpractice."
                ),
                duration_minutes=25,
                question_ids=created_ids[:10],
            )
            exam = exam_service.create_exam(db, teacher, exam_payload)
            exam_service.assign_students(db, teacher, exam.id, [s.id for s in students])
            exam_service.publish_exam(db, teacher, exam.id)
        seed_multi_course(db, teacher, students, password)
        print("Demo seed complete.")
    finally:
        db.close()


def _ensure_course(db: Session, code: str, title: str, color: str, icon: str) -> Course:
    course = db.query(Course).filter(Course.code == code).one_or_none()
    if course:
        return course
    course = Course(code=code, title=title, description=f"DEMO {title} course", semester="1", academic_year="2026-2027", status="ACTIVE", color=color, icon=icon)
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


def _ensure_membership(db: Session, course: Course, teacher: User, role: str = "LEAD") -> None:
    row = (
        db.query(TeacherCourseMembership)
        .filter(TeacherCourseMembership.course_id == course.id, TeacherCourseMembership.teacher_id == teacher.id)
        .one_or_none()
    )
    if row is None:
        db.add(TeacherCourseMembership(course_id=course.id, teacher_id=teacher.id, membership_role=role, status="ACTIVE"))
        db.commit()


def _ensure_enrollment(db: Session, course: Course, student: User) -> None:
    row = (
        db.query(StudentCourseEnrollment)
        .filter(StudentCourseEnrollment.course_id == course.id, StudentCourseEnrollment.student_id == student.id)
        .one_or_none()
    )
    if row is None:
        db.add(StudentCourseEnrollment(course_id=course.id, student_id=student.id, status=EnrollmentStatus.ACTIVE.value))
        db.commit()
    if db.get(StudentProfile, student.id) is None:
        db.add(StudentProfile(user_id=student.id, enrollment_number=f"ENR-{student.email.split('@')[0].replace('.', '').upper()[:10]}", batch="MCA-1", semester="1"))
        db.commit()


def _ensure_small_exam(db: Session, teacher: User, course: Course, students: list[User], title: str, questions: list[tuple]) -> None:
    exam = db.query(Exam).filter(Exam.teacher_id == teacher.id, Exam.title == title).one_or_none()
    if exam:
        return
    qids = []
    for topic, difficulty, text, options, correct in questions:
        payload = QuestionCreate(
            text=text,
            topic=topic,
            difficulty=difficulty,
            marks=1,
            course_id=course.id,
            options=[OptionIn(text=opt, is_correct=(i == correct)) for i, opt in enumerate(options)],
        )
        qids.append(exam_service.create_question(db, teacher, payload).id)
    exam_payload = ExamCreate(
        title=title,
        instructions="DEMO exam. Question and option order is randomized per student.",
        duration_minutes=15,
        question_ids=qids,
        course_id=course.id,
    )
    exam = exam_service.create_exam(db, teacher, exam_payload)
    exam_service.assign_students(db, teacher, exam.id, [s.id for s in students])
    exam_service.publish_exam(db, teacher, exam.id)


def seed_multi_course(db: Session, legacy_teacher: User, students: list[User], password: str) -> None:
    get_or_create_user(db, "Demo Admin", "admin@demo.local", password, UserRole.ADMIN.value)
    t_dbms = get_or_create_user(db, "Teacher DBMS", "teacher.dbms@demo.local", password, UserRole.TEACHER.value)
    t_java = get_or_create_user(db, "Teacher Java", "teacher.java@demo.local", password, UserRole.TEACHER.value)
    t_ds = get_or_create_user(db, "Teacher DS", "teacher.ds@demo.local", password, UserRole.TEACHER.value)
    t_ml = get_or_create_user(db, "Teacher ML", "teacher.ml@demo.local", password, UserRole.TEACHER.value)
    dbms = _ensure_course(db, "DBMS", "Database Management Systems", "#0F766E", "database")
    java = _ensure_course(db, "JAVA", "Java Programming", "#C2410C", "coffee")
    ds = _ensure_course(db, "DS", "Data Structures", "#1D4ED8", "git-branch")
    ml = _ensure_course(db, "ML", "Machine Learning", "#5B5CE6", "sparkles")
    _ensure_membership(db, dbms, t_dbms)
    _ensure_membership(db, java, t_java)
    _ensure_membership(db, ds, t_ds)
    _ensure_membership(db, ml, t_ml)
    _ensure_membership(db, ml, legacy_teacher, "INSTRUCTOR")
    student_a, student_b, student_c = students
    for course in (dbms, java, ds, ml):
        _ensure_enrollment(db, course, student_a)
    _ensure_enrollment(db, ml, student_b)
    _ensure_enrollment(db, ml, student_c)
    _ensure_small_exam(
        db,
        t_dbms,
        dbms,
        [student_a],
        "DBMS Quiz 1",
        [("DBMS", "Easy", "Which statement creates a table?", ["SELECT", "CREATE TABLE", "DROP USER", "GRANT"], 1)],
    )
    _ensure_small_exam(
        db,
        t_java,
        java,
        [student_a],
        "Java Quiz 1",
        [("Java", "Easy", "Which keyword prevents inheritance?", ["static", "final", "volatile", "transient"], 1)],
    )
    _ensure_small_exam(
        db,
        t_ds,
        ds,
        [student_a],
        "DS Quiz 1",
        [("DS", "Easy", "A stack follows which order?", ["FIFO", "LIFO", "Random", "Priority only"], 1)],
    )
    _ensure_small_exam(
        db,
        t_ml,
        ml,
        [student_a, student_b, student_c],
        "ML Quiz 1",
        [("ML", "Easy", "PCA is primarily used for?", ["Clustering labels", "Dimensionality reduction", "Password hashing", "HTTP caching"], 1)],
    )


if __name__ == "__main__":
    seed()
