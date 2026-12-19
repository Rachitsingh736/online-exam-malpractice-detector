from sqlalchemy.orm import Session, joinedload

from app.models.entities import AttemptQuestion, ExamAttempt, ExamQuestion, ExamQuestionOption


def grade_attempt(db: Session, attempt: ExamAttempt) -> tuple[int, int]:
    questions = (
        db.query(AttemptQuestion)
        .options(
            joinedload(AttemptQuestion.exam_question).joinedload(ExamQuestion.options),
            joinedload(AttemptQuestion.answer),
        )
        .filter(AttemptQuestion.attempt_id == attempt.id)
        .all()
    )
    total = 0
    obtained = 0
    for aq in questions:
        marks = aq.exam_question.frozen_marks
        total += marks
        if aq.answer is None:
            continue
        chosen = db.get(ExamQuestionOption, aq.answer.chosen_exam_question_option_id)
        if chosen is not None and chosen.is_correct and chosen.exam_question_id == aq.exam_question_id:
            obtained += marks
    return obtained, total
