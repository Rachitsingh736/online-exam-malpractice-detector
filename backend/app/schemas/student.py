from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class StudentOptionOut(BaseModel):
    attempt_option_ref: str
    label: str
    text: str


class StudentQuestionOut(BaseModel):
    attempt_question_ref: str
    display_number: int
    text: str
    marks: int
    options: list[StudentOptionOut]
    selected_attempt_option_ref: Optional[str] = None


class StudentAttemptOut(BaseModel):
    attempt_ref: str
    exam_id: str
    exam_title: str
    status: str
    server_time: datetime
    deadline_at: datetime
    started_at: datetime
    answered_count: int
    question_count: int
    questions: list[StudentQuestionOut]


class AnswerIn(BaseModel):
    attempt_option_ref: str = Field(min_length=8, max_length=128)


class EventIn(BaseModel):
    client_event_id: str = Field(min_length=4, max_length=64)
    event_type: str
    attempt_question_ref: Optional[str] = None
    client_seq: int = Field(ge=0)
    client_timestamp: datetime
    metadata: Optional[dict[str, Any]] = None


class EventBatchIn(BaseModel):
    events: list[EventIn] = Field(min_length=1, max_length=20)


class SubmitIn(BaseModel):
    events: list[EventIn] = Field(default_factory=list, max_length=40)
