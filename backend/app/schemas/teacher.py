from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class OptionIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    is_correct: bool = False


class QuestionCreate(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    topic: Optional[str] = Field(default=None, max_length=120)
    difficulty: Optional[str] = Field(default=None, max_length=40)
    marks: int = Field(default=1, ge=1, le=100)
    course_id: Optional[str] = None
    options: list[OptionIn]


class QuestionUpdate(QuestionCreate):
    pass


class OptionOut(BaseModel):
    id: str
    text: str
    original_position: int
    is_correct: bool


class QuestionOut(BaseModel):
    id: str
    text: str
    topic: Optional[str]
    difficulty: Optional[str]
    marks: int
    version: int
    archived: bool
    options: list[OptionOut]


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    instructions: Optional[str] = Field(default=None, max_length=8000)
    duration_minutes: int = Field(ge=1, le=600)
    availability_start_at: Optional[datetime] = None
    availability_end_at: Optional[datetime] = None
    question_ids: list[str] = Field(default_factory=list)
    course_id: Optional[str] = None
    offering_id: Optional[str] = None
    assignment_policy: Optional[str] = None


class StudentCreateIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=3, max_length=255)
    enrollment_number: Optional[str] = Field(default=None, max_length=40)
    batch: Optional[str] = Field(default=None, max_length=40)
    semester: Optional[str] = Field(default=None, max_length=40)
    course_ids: list[str] = Field(default_factory=list)
    offering_id: Optional[str] = None
    offering_ids: list[str] = Field(default_factory=list)


class EnrollExistingIn(BaseModel):
    email: Optional[str] = None
    enrollment_number: Optional[str] = None
    course_ids: list[str] = Field(default_factory=list)
    offering_ids: list[str] = Field(default_factory=list)


class CourseCreateIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None
    color: str = Field(default="#5B5CE6", max_length=16)
    icon: str = Field(default="book", max_length=40)
    department_id: Optional[str] = None
    credits: Optional[int] = Field(default=None, ge=0, le=30)


class ExamUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    instructions: Optional[str] = None
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    availability_start_at: Optional[datetime] = None
    availability_end_at: Optional[datetime] = None


class ExamQuestionAdd(BaseModel):
    question_ids: list[str] = Field(min_length=1)


class AssignStudentsIn(BaseModel):
    student_ids: list[str] = Field(default_factory=list)
    assignment_policy: Optional[str] = None


class ReviewIn(BaseModel):
    review_status: str
    teacher_notes: Optional[str] = Field(default=None, max_length=8000)
