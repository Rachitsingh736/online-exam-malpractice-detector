from __future__ import annotations

from app.core.config import settings
from app.models.enums import EvidenceQuality, EventType


def assess_evidence_quality(raw: dict, events: list, n_questions: int) -> dict:
    """Heuristic completeness — not a honesty verdict.

    Criteria (local config, justified for a browser-only prototype):
    - elapsed time below evidence_min_elapsed_seconds cannot support dwell/idle estimates
    - fewer than evidence_min_event_count records usually means the client never flushed
    - visit ratio below evidence_min_visit_ratio means most items were never observed
    - missing SUBMIT_CLICK after a non-trivial session is treated as incomplete telemetry
    """
    reasons: list[str] = []
    elapsed = float(raw.get("elapsed_seconds") or 0)
    n_events = len(events)
    visit_ratio = float(raw.get("question_visit_count") or 0) / max(n_questions, 1)
    types = {e.event_type for e in events}
    has_submit = EventType.SUBMIT_CLICK.value in types
    has_view = EventType.QUESTION_VIEW.value in types

    if n_events == 0:
        reasons.append("No behavioral events were stored for this attempt.")
        quality = EvidenceQuality.INCOMPLETE.value
    elif elapsed < settings.evidence_min_elapsed_seconds:
        reasons.append(
            f"Elapsed time ({elapsed:.1f}s) is below the {settings.evidence_min_elapsed_seconds:.0f}s minimum for informative dwell/idle features."
        )
        quality = EvidenceQuality.INSUFFICIENT.value
    elif n_events < settings.evidence_min_event_count:
        reasons.append(
            f"Only {n_events} events stored (minimum {settings.evidence_min_event_count}) so rates are unstable."
        )
        quality = EvidenceQuality.INSUFFICIENT.value
    elif visit_ratio < settings.evidence_min_visit_ratio:
        reasons.append(
            f"Question visit ratio {visit_ratio:.2f} is below {settings.evidence_min_visit_ratio:.2f}."
        )
        quality = EvidenceQuality.INSUFFICIENT.value
    elif not has_view:
        reasons.append("No QUESTION_VIEW events were stored.")
        quality = EvidenceQuality.INCOMPLETE.value
    elif elapsed >= 20 and not has_submit and EventType.HEARTBEAT.value not in types:
        reasons.append("Session lasted over 20s without SUBMIT_CLICK or HEARTBEAT; telemetry may be truncated.")
        quality = EvidenceQuality.INCOMPLETE.value
    else:
        quality = EvidenceQuality.SUFFICIENT.value

    return {
        "quality": quality,
        "reasons": reasons,
        "event_count": n_events,
        "event_types": sorted(types),
        "elapsed_seconds": elapsed,
        "visit_ratio": round(visit_ratio, 4),
        "has_submit_click": has_submit,
        "message": (
            "Insufficient Behavioral Data — Reliable Integrity Assessment Unavailable"
            if quality != EvidenceQuality.SUFFICIENT.value
            else "Telemetry meets the local evidence-quality minima. This is still not proof of honesty or malpractice."
        ),
        "criteria": {
            "min_elapsed_seconds": settings.evidence_min_elapsed_seconds,
            "min_event_count": settings.evidence_min_event_count,
            "min_visit_ratio": settings.evidence_min_visit_ratio,
        },
    }
