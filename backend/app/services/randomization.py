from __future__ import annotations

import secrets
from collections.abc import Sequence

from app.core.security import fingerprint_order, new_token
from app.models.entities import AttemptOption, AttemptQuestion, ExamQuestion


def secure_shuffle(items: list, rng: secrets.SystemRandom | None = None):
    rng = rng or secrets.SystemRandom()
    shuffled = list(items)
    rng.shuffle(shuffled)
    return shuffled


def build_attempt_mapping(
    exam_questions: Sequence[ExamQuestion],
    existing_fingerprints: set[str],
    rng: secrets.SystemRandom | None = None,
    max_retries: int = 12,
) -> tuple[list[AttemptQuestion], str]:
    rng = rng or secrets.SystemRandom()
    questions = list(exam_questions)
    last: tuple[list[AttemptQuestion], str] | None = None
    for _ in range(max_retries):
        q_order = secure_shuffle(questions, rng)
        attempt_questions: list[AttemptQuestion] = []
        pairs: list[tuple[str, tuple[str, ...]]] = []
        for pos, exam_q in enumerate(q_order, start=1):
            aq = AttemptQuestion(
                exam_question_id=exam_q.id,
                public_ref=new_token(18),
                display_position=pos,
            )
            opt_order = secure_shuffle(list(exam_q.options), rng)
            option_ids = []
            for opt_pos, exam_opt in enumerate(opt_order, start=1):
                ao = AttemptOption(
                    exam_question_option_id=exam_opt.id,
                    public_ref=new_token(18),
                    display_position=opt_pos,
                )
                aq.options.append(ao)
                option_ids.append(exam_opt.id)
            attempt_questions.append(aq)
            pairs.append((exam_q.id, tuple(option_ids)))
        fp = fingerprint_order(pairs)
        last = (attempt_questions, fp)
        if fp not in existing_fingerprints:
            return last
    assert last is not None
    return last
