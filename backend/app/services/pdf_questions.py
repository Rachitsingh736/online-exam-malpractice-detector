"""Extract MCQs from text-based PDFs. Missing answers are never invented."""
from __future__ import annotations

import io
import re

from fastapi import HTTPException

MAX_PDF_BYTES = 5 * 1024 * 1024
_QUESTION = re.compile(r"^(?:question\s*)?(\d+)\s*[:.)]\s*(.+)$", re.I)
_OPTION = re.compile(r"^([A-D])\s*[.)]\s+(.+)$", re.I)
_ANSWER = re.compile(r"^answer\s*[:\-]\s*([A-D])\s*$", re.I)


def extract_pdf_text(content: bytes) -> str:
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Upload a PDF file")
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(status_code=400, detail="PDF files must be 5 MB or smaller")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="PDF text extraction is not installed") from exc
    try:
        reader = PdfReader(io.BytesIO(content))
        if getattr(reader, "is_encrypted", False):
            raise HTTPException(status_code=400, detail="Encrypted PDFs are not supported")
        pages = [(page.extract_text() or "") for page in reader.pages]
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="The PDF could not be read") from exc
    text = "\n".join(pages).strip()
    if not text:
        raise HTTPException(
            status_code=400,
            detail="No text was found. Scanned image PDFs need OCR, which this import does not perform.",
        )
    return text


def parse_question_text(text: str) -> list[dict]:
    questions: list[dict] = []
    current: dict | None = None

    def finish() -> None:
        nonlocal current
        if current is None:
            return
        warnings = list(current["warnings"])
        options = current["options"]
        if len(options) < 2:
            warnings.append("Fewer than two options were detected")
        letters = [item["letter"] for item in options]
        if len(letters) != len(set(letters)):
            warnings.append("Duplicate option letters were detected")
        answer = current["answer"]
        if answer and answer not in letters:
            warnings.append("The answer key does not match an option")
        if not answer:
            warnings.append("No answer key was detected. It was not guessed.")
        current["warnings"] = warnings
        current["valid"] = not warnings and len(options) >= 2 and bool(answer)
        questions.append(current)
        current = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        question_match = _QUESTION.match(line)
        option_match = _OPTION.match(line)
        answer_match = _ANSWER.match(line)
        if question_match:
            finish()
            current = {
                "number": question_match.group(1),
                "text": question_match.group(2).strip(),
                "options": [],
                "answer": None,
                "warnings": [],
            }
            continue
        if current is None:
            continue
        if option_match:
            current["options"].append({"letter": option_match.group(1).upper(), "text": option_match.group(2).strip()})
            continue
        if answer_match:
            if current["answer"]:
                current["warnings"].append("More than one answer key was detected")
            current["answer"] = answer_match.group(1).upper()
            continue
        if current["options"]:
            current["options"][-1]["text"] += " " + line
        else:
            current["text"] += " " + line
    finish()
    return questions
