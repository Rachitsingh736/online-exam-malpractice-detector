"""Shared review-alert states for backend APIs and teacher UI."""
from __future__ import annotations

from typing import Any

from app.models.enums import AttemptStatus, EvidenceQuality, ReviewStatus, ScoringStatus

ALERT_LABELS = {
    "NOT_STARTED": "Not started",
    "IN_PROGRESS": "In progress",
    "ANALYSIS_PENDING": "Analysis pending",
    "INSUFFICIENT_TELEMETRY": "Insufficient telemetry",
    "NO_POLICY_ALERT": "No policy alert",
    "BEHAVIORAL_REVIEW_REQUIRED": "Behavioral review required",
    "ML_REVIEW_REQUIRED": "ML review required",
    "MULTIPLE_REVIEW_SIGNALS": "Multiple review signals",
    "REVIEW_COMPLETED": "Review completed",
    "ANALYSIS_FAILED": "Analysis failed",
}

COMPLETED_REVIEW = {
    ReviewStatus.REVIEWED_NO_ISSUE.value,
    ReviewStatus.REVIEWED_NEEDS_FOLLOW_UP.value,
    ReviewStatus.CONFIRMED_VIOLATION.value,
    "REVIEW_IN_PROGRESS",
    "REFERRED_INSTITUTIONAL",
}


def compose_review_alert(
    *,
    attempt_status: str | None,
    behavioral_triggered: bool,
    ml_flag: bool | None,
    scoring_status: str | None,
    evidence_quality: str | None,
    review_status: str | None,
) -> dict[str, Any]:
    if not attempt_status or attempt_status == "NOT_STARTED":
        code = "NOT_STARTED"
    elif attempt_status == AttemptStatus.IN_PROGRESS.value:
        code = "IN_PROGRESS"
    elif scoring_status == ScoringStatus.FAILED.value:
        code = "ANALYSIS_FAILED"
    elif scoring_status in {None, ScoringStatus.NOT_TRAINED.value} and evidence_quality is None and not behavioral_triggered:
        code = "ANALYSIS_PENDING"
    elif evidence_quality and evidence_quality != EvidenceQuality.SUFFICIENT.value:
        code = "INSUFFICIENT_TELEMETRY"
    elif behavioral_triggered and ml_flag:
        code = "MULTIPLE_REVIEW_SIGNALS"
    elif behavioral_triggered:
        code = "BEHAVIORAL_REVIEW_REQUIRED"
    elif ml_flag:
        code = "ML_REVIEW_REQUIRED"
    else:
        code = "NO_POLICY_ALERT"

    review_completed = bool(review_status and review_status in COMPLETED_REVIEW)
    display = "REVIEW_COMPLETED" if review_completed else code
    return {
        "code": code,
        "display_code": display,
        "label": ALERT_LABELS[display],
        "underlying_label": ALERT_LABELS[code],
        "behavioral_triggered": behavioral_triggered,
        "ml_review_required": bool(ml_flag),
        "review_completed": review_completed,
        "disclaimer": "A review alert is not a finding of misconduct.",
    }
