from __future__ import annotations

import io
import re
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.security import utcnow


def slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-")
    return cleaned[:40] or "exam"


def build_result_pdf(payload: dict) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("TitleLab", parent=styles["Heading1"], textColor=colors.HexColor("#0B1220"), fontSize=18, spaceAfter=4)
    sub = ParagraphStyle("Sub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9, spaceAfter=10)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#111B2E"), fontSize=12, spaceBefore=8)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10, leading=14)

    story = [
        Paragraph("Exam Integrity Lab", title),
        Paragraph("Unofficial academic result statement for local demonstration. Not an accredited transcript.", sub),
        Paragraph("Student result", h2),
    ]
    rows = [
        ["Student", payload["student_name"]],
        ["Enrollment no.", payload.get("enrollment_number") or "—"],
        ["Course", f"{payload['course_code']} — {payload['course_title']}"],
        ["Instructor", payload["instructor"]],
        ["Exam", payload["exam_title"]],
        ["Submitted", payload["submitted_at"]],
        ["Duration", f"{payload['duration_minutes']} minutes"],
        ["Questions", str(payload["question_count"])],
        ["Marks", f"{payload['obtained_marks']} / {payload['total_marks']}"],
        ["Percentage", f"{payload['percentage']:.1f}%"],
        ["Status", payload["status"]],
        ["Receipt", payload["attempt_ref"]],
        ["Issued", payload["issued_at"]],
    ]
    table = Table(rows, colWidths=[40 * mm, 130 * mm])
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F8FAFC")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend([table, Spacer(1, 12), Paragraph("Suspicion scores, behavioral flags, and answer keys are never included on this document.", body)])
    doc.build(story)
    data = buffer.getvalue()
    if not data.startswith(b"%PDF"):
        raise RuntimeError("PDF generation failed")
    return data


def issued_stamp() -> str:
    return utcnow().strftime("%Y-%m-%d %H:%M UTC")
