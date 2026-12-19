from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from app.core.security import hash_password, new_token
from app.models.entities import Course, StudentCourseEnrollment, StudentImportBatch, StudentProfile, User
from app.models.enums import EnrollmentStatus, UserRole
from app.services.access import require_course_access
from app.services.student_identity import inspect_identity, normalize_email, normalize_enrollment, unused_activation

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TEMPLATE_COLUMNS = ["full_name", "email", "enrollment_number", "batch", "semester"]


def template_csv() -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=TEMPLATE_COLUMNS)
    writer.writeheader()
    writer.writerow(
        {
            "full_name": "Student Example",
            "email": "student.example@example.com",
            "enrollment_number": "ENR0001",
            "batch": "2026",
            "semester": "3",
        }
    )
    return buf.getvalue()


def parse_rows(content: bytes, filename: str) -> list[dict]:
    name = filename.lower()
    if name.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Upload CSV. Download the template, then Save As CSV if you started in Excel.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="File must be UTF-8 CSV") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV has no header row")
    headers = [h.strip().lower() for h in reader.fieldnames]
    missing = [c for c in ("full_name", "email") if c not in headers]
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {', '.join(missing)}")
    rows = []
    for i, raw in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        row["_row"] = i
        rows.append(row)
    return rows


def preview_import(db: Session, teacher: User, course_id: str, content: bytes, filename: str, offering_id: str | None = None) -> dict:
    from app.services.academics import offering_for_course

    require_course_access(db, teacher, course_id)
    offering = offering_for_course(db, teacher, course_id, offering_id)
    rows = parse_rows(content, filename)
    emails = [normalize_email(r.get("email")) or "" for r in rows if r.get("email")]
    dup_emails = {email for email, n in Counter(emails).items() if email and n > 1}
    enrollments = [normalize_enrollment(r.get("enrollment_number")) or "" for r in rows if r.get("enrollment_number")]
    dup_enroll = {enr.lower() for enr, n in Counter([e.lower() for e in enrollments if e]).items() if n > 1}
    preview = []
    for row in rows:
        preview.append(_validate_row(db, row, dup_emails, dup_enroll, course_id, offering.id if offering else None))
    return {
        "filename": filename,
        "course_id": course_id,
        "offering_id": offering.id if offering else None,
        "row_count": len(preview),
        "error_count": sum(1 for r in preview if r["errors"]),
        "existing_count": sum(1 for r in preview if r["status"] in {"EXISTING", "ALREADY_ENROLLED"}),
        "create_count": sum(1 for r in preview if r["status"] == "CREATE"),
        "already_enrolled_count": sum(1 for r in preview if r["status"] == "ALREADY_ENROLLED"),
        "conflict_count": sum(1 for r in preview if r["status"] == "CONFLICT"),
        "rows": preview,
    }


def _enrollment_row(db: Session, student_id: str, course_id: str, offering_id: str | None) -> StudentCourseEnrollment | None:
    query = db.query(StudentCourseEnrollment).filter(
        StudentCourseEnrollment.student_id == student_id,
        StudentCourseEnrollment.course_id == course_id,
    )
    if offering_id:
        query = query.filter(StudentCourseEnrollment.offering_id == offering_id)
    return query.one_or_none()


def _validate_row(db: Session, row: dict, dup_emails: set[str], dup_enroll: set[str], course_id: str, offering_id: str | None) -> dict:
    errors: list[str] = []
    email = normalize_email(row.get("email")) or ""
    name = row.get("full_name", "")
    enrollment = normalize_enrollment(row.get("enrollment_number"))
    if not name:
        errors.append("full_name is required")
    if not email:
        errors.append("email is required")
    elif not EMAIL_RE.match(email):
        errors.append("email is invalid")
    if email in dup_emails:
        errors.append("duplicate email in spreadsheet")
    if enrollment and enrollment.lower() in dup_enroll:
        errors.append("duplicate enrollment_number in spreadsheet")
    match = inspect_identity(db, email or None, enrollment)
    if match.status in {"conflict", "role_conflict"}:
        errors.append(match.detail or "identity conflict")
    existing = match.user if match.status == "match" else None
    if existing and not existing.is_active and not existing.must_change_password:
        errors.append("student account is deactivated")
    status = "ERROR"
    if errors:
        status = "CONFLICT" if match.status in {"conflict", "role_conflict"} and not any("required" in e or "invalid" in e or "duplicate" in e for e in errors) else "ERROR"
        if match.status in {"conflict", "role_conflict"}:
            status = "CONFLICT"
    elif existing:
        membership = _enrollment_row(db, existing.id, course_id, offering_id)
        if membership is not None and membership.status == EnrollmentStatus.ACTIVE.value:
            status = "ALREADY_ENROLLED"
        else:
            status = "EXISTING"
    else:
        status = "CREATE"
    return {
        "row": row["_row"],
        "full_name": name,
        "email": email,
        "enrollment_number": enrollment,
        "batch": row.get("batch") or None,
        "semester": row.get("semester") or None,
        "status": status,
        "existing_user_id": existing.id if existing and status not in {"ERROR", "CONFLICT"} else None,
        "errors": errors,
    }


def commit_import(
    db: Session,
    teacher: User,
    course_id: str,
    content: bytes,
    filename: str,
    background_tasks: BackgroundTasks | None = None,
    offering_id: str | None = None,
) -> dict:
    from app.services.account_tokens import issue_token
    from app.services.email_outbox import ensure_link_base, queue_account_email
    from app.services.academics import offering_for_course

    ensure_link_base()
    require_course_access(db, teacher, course_id)
    offering = offering_for_course(db, teacher, course_id, offering_id)
    course = db.get(Course, course_id)
    preview = preview_import(db, teacher, course_id, content, filename, offering_id)
    if any(row["errors"] for row in preview["rows"]):
        raise HTTPException(status_code=400, detail="Fix row errors before confirming the import")
    created = 0
    enrolled = 0
    already = 0
    to_invite: list[User] = []
    for row in preview["rows"]:
        match = inspect_identity(db, row["email"], row["enrollment_number"])
        student = match.user if match.status == "match" else None
        if student is None:
            student = User(
                full_name=row["full_name"],
                email=row["email"],
                password_hash=hash_password(new_token(24)),
                role=UserRole.STUDENT.value,
                must_change_password=True,
                is_active=False,
            )
            db.add(student)
            db.flush()
            db.add(
                StudentProfile(
                    user_id=student.id,
                    enrollment_number=row["enrollment_number"],
                    batch=row["batch"],
                    semester=row["semester"],
                )
            )
            created += 1
            to_invite.append(student)
        membership = _enrollment_row(db, student.id, course_id, offering.id if offering else None)
        if membership is None:
            db.add(
                StudentCourseEnrollment(
                    course_id=course_id,
                    student_id=student.id,
                    offering_id=offering.id if offering else None,
                    status=EnrollmentStatus.ACTIVE.value,
                    enrolled_by_id=teacher.id,
                )
            )
            enrolled += 1
        elif membership.status != EnrollmentStatus.ACTIVE.value:
            membership.status = EnrollmentStatus.ACTIVE.value
            membership.deactivated_at = None
            membership.removed_by_id = None
            membership.removal_reason = None
            membership.enrolled_by_id = teacher.id
            enrolled += 1
        else:
            already += 1
    summary = {
        "created": created,
        "enrolled": enrolled,
        "already_enrolled": already,
        "filename": filename,
        "course_code": course.code if course else None,
    }
    batch = StudentImportBatch(
        teacher_id=teacher.id,
        course_id=course_id,
        filename=filename,
        created_count=created,
        enrolled_count=enrolled,
        error_count=0,
        summary_json=json.dumps(summary),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    email_summary = {"queued": 0, "accepted": 0, "failed": 0, "skipped": len(preview["rows"]) - len(to_invite)}
    for student in to_invite:
        if unused_activation(db, student):
            email_summary["skipped"] += 1
            continue
        try:
            raw = issue_token(db, student, "ACTIVATE", hours=72)
            db.commit()
            info = queue_account_email(db, student, "ACTIVATE", raw, background_tasks)
            status = info["email"]["status"]
            if status == "FAILED":
                email_summary["failed"] += 1
            elif status == "ACCEPTED_FOR_DELIVERY":
                email_summary["accepted"] += 1
            else:
                email_summary["queued"] += 1
        except Exception:
            email_summary["failed"] += 1
    return {
        "import_id": batch.id,
        "created": created,
        "enrolled": enrolled,
        "already_enrolled": already,
        "summary": summary,
        "email_summary": email_summary,
    }


def list_imports(db: Session, teacher: User) -> list[dict]:
    from app.services.access import teacher_course_ids

    allowed = teacher_course_ids(db, teacher)
    if not allowed:
        return []
    rows = (
        db.query(StudentImportBatch)
        .filter(StudentImportBatch.course_id.in_(allowed))
        .order_by(StudentImportBatch.created_at.desc())
        .all()
    )
    out = []
    for row in rows:
        out.append(
            {
                "id": row.id,
                "filename": row.filename,
                "course_id": row.course_id,
                "created_count": row.created_count,
                "enrolled_count": row.enrolled_count,
                "error_count": row.error_count,
                "created_at": row.created_at,
                "summary": json.loads(row.summary_json or "{}"),
            }
        )
    return out
