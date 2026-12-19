"""Idempotent synthetic demonstration data for a local presentation.

Refuses production. Never emails. Never changes an existing administrator.
"""
from __future__ import annotations

import argparse
import os
import tempfile
import secrets
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy.orm import Session, joinedload

from app.core.config import BACKEND_ROOT, settings
from app.core.security import hash_password, new_token, utcnow, verify_password
from app.db.session import SessionLocal
from app.models.entities import (
    AcademicYear,
    AdmissionBatch,
    AttemptAnswer,
    BehaviorEvent,
    Course,
    CourseOffering,
    Department,
    Exam,
    ExamAssignment,
    ExamAttempt,
    ExamQuestion,
    Institution,
    Program,
    QuestionBankOption,
    QuestionBankQuestion,
    SectionGroup,
    SemesterLevel,
    StudentCourseEnrollment,
    StudentProfile,
    TeacherCourseMembership,
    TeacherOfferingAssignment,
    User,
)
from app.models.enums import EnrollmentStatus, ExamStatus, UserRole
from app.scripts.presentation_catalog import (
    EXAM_TITLES,
    QUESTIONS,
    RELEASE_COMPLETED,
    SCORE_CORRECT,
    STUDENT_NAMES,
    SUBJECTS,
    TEACHERS,
)
from app.services.academics import offering_key
from app.services.exam_service import _attach_live_questions
from app.services.grading import grade_attempt
from app.services.randomization import build_attempt_mapping

DEMO_NOTE = "Demonstration record. Synthetic academic data for a local presentation."
CREDENTIALS_DEFAULT = BACKEND_ROOT / "local" / "demo_credentials.txt"


@dataclass
class Summary:
    created: dict[str, int]
    reused: dict[str, int]
    messages: list[str]

    def bump(self, key: str, new: bool) -> None:
        bucket = self.created if new else self.reused
        bucket[key] = bucket.get(key, 0) + 1


def _password() -> str:
    return secrets.token_urlsafe(12) + "A7"


def _refuse_production() -> None:
    if settings.environment.lower() not in {"development", "test"}:
        print("Demo data requires development or test mode.", file=sys.stderr)
        raise SystemExit(2)


def _get_or_create(db: Session, model, where: dict, values: dict, summary: Summary, label: str):
    row = db.query(model).filter_by(**where).one_or_none()
    if row is not None:
        summary.bump(label, False)
        return row
    row = model(**values)
    db.add(row)
    db.flush()
    summary.bump(label, True)
    return row


def _read_credentials(path: Path | None) -> dict[str, str]:
    found: dict[str, str] = {}
    if path is None or not path.exists():
        return found
    for line in path.read_text().splitlines():
        if line.startswith("#") or not line.strip() or line.startswith("Role"):
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[1].endswith("@demo.example") and parts[2] != "(unchanged)":
            found[parts[1]] = parts[2]
    return found


def _demo_password(user: User, email: str, known: dict[str, str]) -> str:
    previous = known.get(email)
    if previous and verify_password(previous, user.password_hash):
        return previous
    password = _password()
    user.password_hash = hash_password(password)
    return password


def _write_credentials(path: Path, rows: list[tuple[str, str, str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Local demonstration credentials. Synthetic accounts only.",
        "# Do not commit this file. Do not use these addresses in production.",
        f"# Generated {datetime.now(timezone.utc).isoformat()}",
        "",
        f"{'Role':<10} {'Email':<32} {'Password':<28} Notes",
    ]
    for role, email, password, note in rows:
        lines.append(f"{role:<10} {email:<32} {password:<28} {note}")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as handle:
        temp_path = Path(handle.name)
        handle.write("\n".join(lines) + "\n")
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def apply_presentation_demo(db: Session, credentials_path: Path | None, dry_run: bool, *, shared_cohort: bool = False) -> Summary:
    _refuse_production()
    summary = Summary(created={}, reused={}, messages=[])
    admins = db.query(User).filter(User.role == UserRole.ADMIN.value).all()
    if not admins:
        raise RuntimeError("Create the first administrator before loading demonstration data.")
    summary.messages.append(f"Preserved {len(admins)} administrator account(s).")

    inst = db.query(Institution).order_by(Institution.created_at).first()
    if inst is None:
        inst = Institution(name="Exam Integrity Lab (Demonstration)", code="EIL", updated_at=utcnow())
        db.add(inst)
        db.flush()
        summary.messages.append("Created the demonstration institution.")
    elif inst.name in {"Institution", "MAIN"} or inst.code == "MAIN":
        inst.name = "Exam Integrity Lab (Demonstration)"
        inst.code = "EIL"
        inst.updated_at = utcnow()
        summary.messages.append("Renamed the placeholder institution for this demonstration.")

    dept = _get_or_create(
        db,
        Department,
        {"code": "CA", "institution_id": inst.id},
        {"institution_id": inst.id, "name": "Department of Computer Applications", "code": "CA", "status": "ACTIVE", "updated_at": utcnow()},
        summary,
        "departments",
    )
    program = _get_or_create(
        db,
        Program,
        {"code": "MCA", "institution_id": inst.id},
        {"institution_id": inst.id, "department_id": dept.id, "name": "Master of Computer Applications", "code": "MCA", "status": "ACTIVE", "updated_at": utcnow()},
        summary,
        "programs",
    )
    year = _get_or_create(
        db,
        AcademicYear,
        {"label": "2026–2027", "institution_id": inst.id},
        {"institution_id": inst.id, "label": "2026–2027", "status": "ACTIVE"},
        summary,
        "academic_years",
    )
    semester = _get_or_create(
        db,
        SemesterLevel,
        {"program_id": program.id, "name": "Semester I"},
        {"program_id": program.id, "name": "Semester I", "sequence": 1, "status": "ACTIVE"},
        summary,
        "semesters",
    )
    section = _get_or_create(
        db,
        SectionGroup,
        {"institution_id": inst.id, "name": "MCA-1A"},
        {"institution_id": inst.id, "name": "MCA-1A", "status": "ACTIVE"},
        summary,
        "sections",
    )
    batch = _get_or_create(
        db,
        AdmissionBatch,
        {"institution_id": inst.id, "label": "MCA-2026"},
        {"institution_id": inst.id, "label": "MCA-2026", "status": "ACTIVE"},
        summary,
        "batches",
    )

    courses: list[Course] = []
    for code, title, _short in SUBJECTS:
        course = db.query(Course).filter(Course.code == code).one_or_none()
        if course is None:
            course = Course(
                code=code,
                title=title,
                description=DEMO_NOTE,
                semester="Semester I",
                academic_year="2026–2027",
                department_id=dept.id,
                credits=4,
                status="ACTIVE",
            )
            db.add(course)
            db.flush()
            summary.bump("subjects", True)
        else:
            summary.bump("subjects", False)
        courses.append(course)

    offerings: list[CourseOffering] = []
    for course in courses:
        key = offering_key(course.id, program.id, year.id, None, semester.id, section.id, batch.id)
        offering = db.query(CourseOffering).filter(CourseOffering.offering_key == key).one_or_none()
        if offering is None:
            offering = CourseOffering(
                course_id=course.id,
                program_id=program.id,
                academic_year_id=year.id,
                semester_id=semester.id,
                section_id=section.id,
                batch_id=batch.id,
                offering_key=key,
                status="ACTIVE",
                updated_at=utcnow(),
            )
            db.add(offering)
            db.flush()
            summary.bump("offerings", True)
        else:
            summary.bump("offerings", False)
        offerings.append(offering)

    credential_rows: list[tuple[str, str, str, str]] = []
    known_passwords = _read_credentials(credentials_path)
    teachers: list[User] = []
    for email, name, index in TEACHERS:
        user = db.query(User).filter(User.email == email).one_or_none()
        if user is None:
            password = _password()
            user = User(
                full_name=name,
                email=email,
                password_hash=hash_password(password),
                role=UserRole.TEACHER.value,
                is_active=True,
                must_change_password=False,
            )
            db.add(user)
            db.flush()
            summary.bump("teachers", True)
            credential_rows.append(("TEACHER", email, password, name))
        else:
            if user.role != UserRole.TEACHER.value:
                raise RuntimeError(f"{email} already exists with a different role")
            summary.bump("teachers", False)
            credential_rows.append(("TEACHER", email, _demo_password(user, email, known_passwords), name))
        teachers.append(user)
        offering = offerings[index]
        membership = (
            db.query(TeacherCourseMembership)
            .filter(TeacherCourseMembership.course_id == offering.course_id, TeacherCourseMembership.teacher_id == user.id)
            .one_or_none()
        )
        if membership is None:
            db.add(TeacherCourseMembership(course_id=offering.course_id, teacher_id=user.id, membership_role="INSTRUCTOR", status="ACTIVE"))
        elif membership.status != "ACTIVE":
            membership.status = "ACTIVE"
        assignment = (
            db.query(TeacherOfferingAssignment)
            .filter(TeacherOfferingAssignment.offering_id == offering.id, TeacherOfferingAssignment.teacher_id == user.id)
            .one_or_none()
        )
        if assignment is None:
            db.add(TeacherOfferingAssignment(offering_id=offering.id, teacher_id=user.id, status="ACTIVE"))
        elif assignment.status != "ACTIVE":
            assignment.status = "ACTIVE"

    students: list[User] = []
    names = list(STUDENT_NAMES)
    if shared_cohort:
        names.extend(f"Shared Student {n}" for n in range(1, 5))
    for i, name in enumerate(names, start=1):
        email = f"student{i:02d}@demo.example"
        enrollment = f"MCA26{i:03d}"
        user = db.query(User).filter(User.email == email).one_or_none()
        if user is None:
            password = _password()
            user = User(
                full_name=name,
                email=email,
                password_hash=hash_password(password),
                role=UserRole.STUDENT.value,
                is_active=True,
                must_change_password=False,
            )
            db.add(user)
            db.flush()
            db.add(StudentProfile(user_id=user.id, enrollment_number=enrollment, batch="MCA-2026", semester="Semester I"))
            summary.bump("students", True)
            credential_rows.append(("STUDENT", email, password, name))
        else:
            if user.role != UserRole.STUDENT.value:
                raise RuntimeError(f"{email} already exists with a different role")
            summary.bump("students", False)
            credential_rows.append(("STUDENT", email, _demo_password(user, email, known_passwords), name))
            if user.profile is None:
                db.add(StudentProfile(user_id=user.id, enrollment_number=enrollment, batch="MCA-2026", semester="Semester I"))
        students.append(user)
        targets = offerings if i > len(STUDENT_NAMES) else [offerings[(i - 1) // 4]]
        for offering in targets:
            row = (
                db.query(StudentCourseEnrollment)
                .filter(StudentCourseEnrollment.student_id == user.id, StudentCourseEnrollment.offering_id == offering.id)
                .one_or_none()
            )
            if row is None:
                db.add(
                    StudentCourseEnrollment(
                        course_id=offering.course_id,
                        student_id=user.id,
                        offering_id=offering.id,
                        status=EnrollmentStatus.ACTIVE.value,
                    )
                )
                summary.bump("enrollments", True)
            else:
                summary.bump("enrollments", False)

    questions_by_course: dict[str, list[QuestionBankQuestion]] = {}
    for course, teacher in zip(courses, teachers):
        bank: list[QuestionBankQuestion] = []
        for text, options, correct, topic, difficulty in QUESTIONS[course.code]:
            existing = (
                db.query(QuestionBankQuestion)
                .filter(QuestionBankQuestion.teacher_id == teacher.id, QuestionBankQuestion.text == text)
                .one_or_none()
            )
            if existing is None:
                question = QuestionBankQuestion(
                    teacher_id=teacher.id,
                    course_id=course.id,
                    text=text,
                    topic=topic,
                    difficulty=difficulty,
                    marks=2,
                )
                db.add(question)
                db.flush()
                for position, option_text in enumerate(options, start=1):
                    db.add(
                        QuestionBankOption(
                            question_id=question.id,
                            text=option_text,
                            original_position=position,
                            is_correct=position - 1 == correct,
                        )
                    )
                summary.bump("questions", True)
                bank.append(question)
            else:
                summary.bump("questions", False)
                bank.append(existing)
        db.flush()
        loaded = (
            db.query(QuestionBankQuestion)
            .options(joinedload(QuestionBankQuestion.options))
            .filter(QuestionBankQuestion.id.in_([item.id for item in bank]))
            .all()
        )
        by_id = {item.id: item for item in loaded}
        questions_by_course[course.id] = [by_id[item.id] for item in bank]

    now = utcnow()
    for index, (course, teacher, offering) in enumerate(zip(courses, teachers, offerings)):
        completed_title, upcoming_title = EXAM_TITLES[course.code]
        bank = questions_by_course[course.id]
        cohort = students[index * 4 : (index + 1) * 4]
        completed = db.query(Exam).filter(Exam.title == completed_title, Exam.teacher_id == teacher.id).one_or_none()
        if completed is None:
            completed = Exam(
                teacher_id=teacher.id,
                course_id=course.id,
                offering_id=offering.id,
                title=completed_title,
                instructions=DEMO_NOTE,
                duration_minutes=20,
                availability_start_at=now - timedelta(days=14),
                availability_end_at=now - timedelta(days=7),
                status=ExamStatus.DRAFT.value,
            )
            db.add(completed)
            db.flush()
            _attach_live_questions(db, teacher, completed, [item.id for item in bank[:5]])
            summary.bump("exams", True)
        else:
            summary.bump("exams", False)
        assigned_completed = {row.student_id for row in db.query(ExamAssignment).filter(ExamAssignment.exam_id == completed.id)}
        for student in cohort:
            if student.id not in assigned_completed:
                db.add(ExamAssignment(exam_id=completed.id, student_id=student.id))
        if completed.status == ExamStatus.DRAFT.value:
            completed.status = ExamStatus.PUBLISHED.value
            completed.published_at = now - timedelta(days=10)
        db.flush()
        db.expire(completed, ["questions", "assignments"])
        exam_questions = (
            db.query(ExamQuestion)
            .options(joinedload(ExamQuestion.options))
            .filter(ExamQuestion.exam_id == completed.id)
            .order_by(ExamQuestion.initial_author_order)
            .all()
        )
        if len(exam_questions) != 5:
            raise RuntimeError(f"{completed.title} has {len(exam_questions)} frozen questions; expected 5")
        for student_offset, student in enumerate(cohort):
            existing_attempt = (
                db.query(ExamAttempt)
                .filter(ExamAttempt.exam_id == completed.id, ExamAttempt.student_id == student.id)
                .one_or_none()
            )
            if existing_attempt is not None:
                summary.bump("attempts", False)
                continue
            start = now - timedelta(days=9, hours=student_offset, minutes=12)
            duration = timedelta(minutes=6 + student_offset * 3)
            mapping, fingerprint = build_attempt_mapping(list(exam_questions), set())
            attempt = ExamAttempt(
                exam_id=completed.id,
                student_id=student.id,
                public_ref=new_token(18),
                status="IN_PROGRESS",
                started_at=start,
                deadline_at=start + timedelta(minutes=20),
                question_option_order_fingerprint=fingerprint,
            )
            attempt.questions = mapping
            db.add(attempt)
            db.flush()
            n_correct = SCORE_CORRECT[index][student_offset]
            exam_question_map = {question.id: question for question in exam_questions}
            db.flush()
            for position, aq in enumerate(attempt.questions):
                exam_q = exam_question_map[aq.exam_question_id]
                correct = next(option for option in exam_q.options if option.is_correct)
                wrong = next(option for option in exam_q.options if not option.is_correct)
                chosen = correct if position < n_correct else wrong
                db.add(
                    AttemptAnswer(
                        attempt_question_id=aq.id,
                        chosen_exam_question_option_id=chosen.id,
                        changed_count=0,
                    )
                )
            db.flush()
            obtained, total = grade_attempt(db, attempt)
            attempt.obtained_marks = obtained
            attempt.total_marks = total
            attempt.submitted_at = start + duration
            attempt.status = "SUBMITTED"
            _synthetic_events(db, attempt, student_offset, start)
            summary.bump("attempts", True)
        if RELEASE_COMPLETED[course.code]:
            completed.results_released = True
        completed.status = ExamStatus.CLOSED.value
        completed.availability_start_at = now - timedelta(days=14)
        completed.availability_end_at = now - timedelta(days=7)

        upcoming = db.query(Exam).filter(Exam.title == upcoming_title, Exam.teacher_id == teacher.id).one_or_none()
        if upcoming is None:
            upcoming = Exam(
                teacher_id=teacher.id,
                course_id=course.id,
                offering_id=offering.id,
                title=upcoming_title,
                instructions=DEMO_NOTE,
                duration_minutes=20,
                availability_start_at=now + timedelta(days=2),
                availability_end_at=now + timedelta(days=9),
                status=ExamStatus.DRAFT.value,
            )
            db.add(upcoming)
            db.flush()
            _attach_live_questions(db, teacher, upcoming, [item.id for item in bank[5:10]])
            summary.bump("exams", True)
        else:
            summary.bump("exams", False)
        assigned_upcoming = {row.student_id for row in db.query(ExamAssignment).filter(ExamAssignment.exam_id == upcoming.id)}
        for student in cohort:
            if student.id not in assigned_upcoming:
                db.add(ExamAssignment(exam_id=upcoming.id, student_id=student.id))
        if upcoming.status == ExamStatus.DRAFT.value:
            upcoming.status = ExamStatus.PUBLISHED.value
            upcoming.published_at = now

    if dry_run:
        db.rollback()
        summary.messages.append("Dry run: no rows were committed.")
        return summary
    db.commit()
    if credentials_path is not None:
        _write_credentials(credentials_path, credential_rows)
        checked = 0
        for role, email, password, _note in credential_rows:
            if password == "(unchanged)":
                continue
            user = db.query(User).filter(User.email == email).one()
            if not verify_password(password, user.password_hash):
                raise RuntimeError(f"Generated password did not verify for {role.lower()} account")
            checked += 1
        summary.messages.append(f"Wrote local credentials to {credentials_path}")
        summary.messages.append(f"Verified password hashes for {checked} newly created accounts.")
    return summary


def _synthetic_events(db: Session, attempt: ExamAttempt, pattern: int, start: datetime) -> None:
    events: list[tuple[str, int, timedelta, dict]] = []
    if pattern == 0:
        events = []
    elif pattern == 1:
        events = [
            ("DOCUMENT_HIDDEN", 1, timedelta(minutes=2), {"source": "demo_synthetic", "visibility": "hidden"}),
            ("DOCUMENT_VISIBLE", 2, timedelta(minutes=2, seconds=40), {"source": "demo_synthetic", "visibility": "visible"}),
        ]
    elif pattern == 2:
        events = [
            ("DOCUMENT_HIDDEN", 1, timedelta(minutes=1), {"source": "demo_synthetic", "visibility": "hidden"}),
            ("DOCUMENT_VISIBLE", 2, timedelta(minutes=1, seconds=25), {"source": "demo_synthetic", "visibility": "visible"}),
            ("WINDOW_BLUR", 3, timedelta(minutes=3), {"source": "demo_synthetic"}),
            ("WINDOW_FOCUS", 4, timedelta(minutes=3, seconds=8), {"source": "demo_synthetic"}),
            ("DOCUMENT_HIDDEN", 5, timedelta(minutes=6), {"source": "demo_synthetic", "visibility": "hidden"}),
            ("DOCUMENT_VISIBLE", 6, timedelta(minutes=6, seconds=50), {"source": "demo_synthetic", "visibility": "visible"}),
        ]
    else:
        events = [
            ("WINDOW_BLUR", 1, timedelta(minutes=4), {"source": "demo_synthetic"}),
            ("WINDOW_FOCUS", 2, timedelta(minutes=4, seconds=12), {"source": "demo_synthetic"}),
        ]
    import json

    for event_type, seq, offset, meta in events:
        db.add(
            BehaviorEvent(
                attempt_id=attempt.id,
                client_event_id=f"demo-{attempt.id}-{seq}",
                event_type=event_type,
                client_seq=seq,
                client_timestamp=start + offset,
                server_received_at=start + offset + timedelta(seconds=1),
                sanitized_metadata_json=json.dumps(meta),
            )
        )


def main() -> None:
    _refuse_production()
    parser = argparse.ArgumentParser(description="Load synthetic MCA demonstration records.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--shared-cohort", action="store_true", help="Opt-in extra four shared students across five offerings. Does not replace existing demo students.")
    parser.add_argument("--credentials-file", default=str(CREDENTIALS_DEFAULT))
    args = parser.parse_args()
    if not args.dry_run and not args.apply:
        print("Pass --dry-run or --apply.", file=sys.stderr)
        raise SystemExit(2)
    print("Using the configured local database.")
    db = SessionLocal()
    try:
        summary = apply_presentation_demo(db, Path(args.credentials_file) if args.apply else None, args.dry_run, shared_cohort=args.shared_cohort)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    print("created", summary.created)
    print("reused", summary.reused)
    for message in summary.messages:
        print(message)
    if args.apply:
        print("Passwords are only in the credentials file. They were not printed here.")


if __name__ == "__main__":
    main()
