"""CSV question import. Separate from student roster CSV. Missing answers are rejected."""
from __future__ import annotations

import csv
import io

from fastapi import HTTPException

TEMPLATE = "text,option_a,option_b,option_c,option_d,answer,topic,difficulty,marks\n"


def parse_question_csv(content: bytes) -> list[dict]:
    if len(content) > 1_000_000:
        raise HTTPException(status_code=400, detail="CSV files must be 1 MB or smaller")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 text") from exc
    reader = csv.DictReader(io.StringIO(text))
    fields = {name.strip().lower() for name in (reader.fieldnames or [])}
    required = {"text", "option_a", "option_b", "option_c", "option_d", "answer"}
    if not required.issubset(fields):
        raise HTTPException(status_code=400, detail="CSV needs text, option_a, option_b, option_c, option_d, and answer columns")
    questions = []
    for number, row in enumerate(reader, start=1):
        normalized = {(key or "").strip().lower(): (value or "").strip() for key, value in row.items()}
        options = [
            {"letter": letter, "text": normalized.get(f"option_{letter.lower()}", "")}
            for letter in ("A", "B", "C", "D")
        ]
        answer = normalized.get("answer", "").upper()
        warnings = []
        if not normalized.get("text"):
            warnings.append("Question text is missing")
        if any(not option["text"] for option in options):
            warnings.append("Every option A–D needs text")
        if len({option["text"].lower() for option in options if option["text"]}) < 4:
            warnings.append("Options must be different")
        if answer not in {"A", "B", "C", "D"}:
            warnings.append("Answer must be A, B, C, or D. It is not guessed.")
            answer = ""
        questions.append(
            {
                "number": number,
                "text": normalized.get("text", ""),
                "topic": normalized.get("topic") or "General",
                "difficulty": normalized.get("difficulty") or "Medium",
                "marks": normalized.get("marks") or "1",
                "options": options,
                "answer": answer,
                "warnings": warnings,
                "valid": not warnings,
            }
        )
    if len(questions) > 200:
        raise HTTPException(status_code=400, detail="Import at most 200 questions at a time")
    return questions
