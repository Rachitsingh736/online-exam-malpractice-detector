from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import require_admin
from app.core.security import utcnow
from app.db.session import get_db
from app.models.entities import (
    AcademicTerm,
    AcademicYear,
    AdmissionBatch,
    CourseOffering,
    Department,
    Course,
    Exam,
    ExamAttempt,
    ManualReview,
    Program,
    SectionGroup,
    SemesterLevel,
    User,
)
from app.models.enums import AttemptStatus, ExamStatus, UserRole
from app.services import academics

router = APIRouter(prefix="/admin", tags=["academics"])


class NamedIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=40)


class ProgramIn(NamedIn):
    department_id: str | None = None


class YearIn(BaseModel):
    label: str = Field(min_length=4, max_length=40)


class TermIn(BaseModel):
    academic_year_id: str
    name: str = Field(min_length=2, max_length=80)


class SemesterIn(BaseModel):
    program_id: str
    name: str = Field(min_length=2, max_length=80)
    sequence: int = Field(default=1, ge=1, le=20)


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class OfferingIn(BaseModel):
    course_id: str
    program_id: str
    academic_year_id: str
    term_id: str | None = None
    semester_id: str | None = None
    section_id: str | None = None
    batch_id: str | None = None


class StatusIn(BaseModel):
    status: str = Field(pattern="^(ACTIVE|ARCHIVED)$")


class InstitutionIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact_email: str | None = None


def _save(db: Session, row):
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="That record already exists") from exc
    db.refresh(row)
    return row


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    teachers = db.query(User).filter(User.role == UserRole.TEACHER.value)
    now_count = db.query(ExamAttempt).filter(ExamAttempt.status == AttemptStatus.IN_PROGRESS.value).count()
    submitted = db.query(ExamAttempt).filter(ExamAttempt.status == AttemptStatus.SUBMITTED.value)
    reviewed_ids = {row[0] for row in db.query(ManualReview.attempt_id).all()}
    awaiting = sum(1 for row in submitted.all() if row.id not in reviewed_ids)
    return {
        "teachers": teachers.count(),
        "active_teachers": teachers.filter(User.is_active.is_(True)).count(),
        "pending_invitations": teachers.filter(User.is_active.is_(False), User.must_change_password.is_(True)).count(),
        "students": db.query(User).filter(User.role == UserRole.STUDENT.value).count(),
        "active_offerings": db.query(CourseOffering).filter(CourseOffering.status == "ACTIVE").count(),
        "programs": db.query(Program).count(),
        "subjects": db.query(Course).count(),
        "departments": db.query(Department).count(),
        "published_exams": db.query(Exam).filter(Exam.status == ExamStatus.PUBLISHED.value).count(),
        "ongoing_attempts": now_count,
        "submitted_attempts": submitted.count(),
        "attempts_awaiting_review": awaiting,
    }


@router.get("/institution")
def get_institution(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = academics.institution(db)
    return {"id": row.id, "name": row.name, "code": row.code, "contact_email": row.contact_email}


@router.patch("/institution")
def update_institution(payload: InstitutionIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = academics.institution(db)
    row.name = payload.name.strip()
    row.contact_email = payload.contact_email
    row.updated_at = utcnow()
    db.commit()
    return {"id": row.id, "name": row.name, "code": row.code, "contact_email": row.contact_email}


@router.get("/departments")
def departments(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(Department).order_by(Department.name).all()
    return [{"id": row.id, "name": row.name, "code": row.code, "status": row.status} for row in rows]


@router.post("/departments")
def create_department(payload: NamedIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = Department(
        institution_id=academics.institution(db).id,
        name=payload.name.strip(),
        code=academics._code(payload.code),
        status="ACTIVE",
        updated_at=utcnow(),
    )
    saved = _save(db, row)
    return {"id": saved.id, "name": saved.name, "code": saved.code, "status": saved.status}


@router.get("/programs")
def programs(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(Program).order_by(Program.name).all()
    return [
        {"id": row.id, "name": row.name, "code": row.code, "department_id": row.department_id, "status": row.status}
        for row in rows
    ]


@router.post("/programs")
def create_program(payload: ProgramIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = Program(
        institution_id=academics.institution(db).id,
        department_id=payload.department_id,
        name=payload.name.strip(),
        code=academics._code(payload.code),
        status="ACTIVE",
        updated_at=utcnow(),
    )
    saved = _save(db, row)
    return {"id": saved.id, "name": saved.name, "code": saved.code, "status": saved.status}


@router.get("/academic-years")
def years(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(AcademicYear).order_by(AcademicYear.label).all()
    return [{"id": row.id, "label": row.label, "status": row.status} for row in rows]


@router.post("/academic-years")
def create_year(payload: YearIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = AcademicYear(institution_id=academics.institution(db).id, label=payload.label.strip(), status="ACTIVE")
    saved = _save(db, row)
    return {"id": saved.id, "label": saved.label, "status": saved.status}


@router.post("/terms")
def create_term(payload: TermIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    if db.get(AcademicYear, payload.academic_year_id) is None:
        raise HTTPException(status_code=404, detail="Academic year not found")
    row = AcademicTerm(academic_year_id=payload.academic_year_id, name=payload.name.strip(), status="ACTIVE")
    saved = _save(db, row)
    return {"id": saved.id, "name": saved.name, "academic_year_id": saved.academic_year_id}


@router.get("/terms")
def terms(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(AcademicTerm).order_by(AcademicTerm.name).all()
    return [{"id": row.id, "name": row.name, "academic_year_id": row.academic_year_id, "status": row.status} for row in rows]


@router.post("/semesters")
def create_semester(payload: SemesterIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    if db.get(Program, payload.program_id) is None:
        raise HTTPException(status_code=404, detail="Program not found")
    row = SemesterLevel(program_id=payload.program_id, name=payload.name.strip(), sequence=payload.sequence, status="ACTIVE")
    saved = _save(db, row)
    return {"id": saved.id, "name": saved.name, "program_id": saved.program_id, "sequence": saved.sequence}


@router.patch("/semesters/{semester_id}")
def update_semester(semester_id: str, payload: SemesterIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = db.get(SemesterLevel, semester_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Semester not found")
    if db.get(Program, payload.program_id) is None:
        raise HTTPException(status_code=404, detail="Program not found")
    row.program_id = payload.program_id
    row.name = payload.name.strip()
    row.sequence = payload.sequence
    db.commit()
    return {"id": row.id, "name": row.name, "program_id": row.program_id, "sequence": row.sequence, "status": row.status}


@router.get("/semesters")
def semesters(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(SemesterLevel).order_by(SemesterLevel.sequence).all()
    return [{"id": row.id, "name": row.name, "program_id": row.program_id, "sequence": row.sequence, "status": row.status} for row in rows]


@router.post("/sections")
def create_section(payload: NameIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = SectionGroup(institution_id=academics.institution(db).id, name=payload.name.strip(), status="ACTIVE")
    saved = _save(db, row)
    return {"id": saved.id, "name": saved.name, "status": saved.status}


@router.get("/sections")
def sections(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(SectionGroup).order_by(SectionGroup.name).all()
    return [{"id": row.id, "name": row.name, "status": row.status} for row in rows]


@router.post("/batches")
def create_batch(payload: YearIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = AdmissionBatch(institution_id=academics.institution(db).id, label=payload.label.strip(), status="ACTIVE")
    saved = _save(db, row)
    return {"id": saved.id, "label": saved.label, "status": saved.status}


@router.get("/batches")
def batches(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(AdmissionBatch).order_by(AdmissionBatch.label).all()
    return [{"id": row.id, "label": row.label, "status": row.status} for row in rows]


@router.get("/offerings")
def offerings(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [academics.serialize_offering(row, db) for row in academics.list_offerings(db)]


@router.post("/offerings")
def create_offering(payload: OfferingIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = academics.create_offering(
        db,
        payload.course_id,
        payload.program_id,
        payload.academic_year_id,
        payload.term_id,
        payload.semester_id,
        payload.section_id,
        payload.batch_id,
    )
    row = next(item for item in academics.list_offerings(db) if item.id == row.id)
    return academics.serialize_offering(row, db)


@router.post("/offerings/{offering_id}/teachers/{teacher_id}")
def assign_offering_teacher(offering_id: str, teacher_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return academics.assign_teacher(db, offering_id, teacher_id)


@router.delete("/offerings/{offering_id}/teachers/{teacher_id}")
def remove_offering_teacher(offering_id: str, teacher_id: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return academics.remove_teacher(db, offering_id, teacher_id)


@router.patch("/offerings/{offering_id}")
def set_offering_status(offering_id: str, payload: StatusIn, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    row = db.get(CourseOffering, offering_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Course offering not found")
    row.status = payload.status
    row.updated_at = utcnow()
    db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/structure")
def structure(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return {
        "institution": get_institution(db),
        "departments": departments(db),
        "programs": programs(db),
        "academic_years": years(db),
        "terms": terms(db),
        "semesters": semesters(db),
        "sections": sections(db),
        "batches": batches(db),
        "offerings": offerings(db),
    }
