"""Deterministic, versioned behavioral review rules. Observations, not cheating verdicts."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.core.security import iso_utc, optional_aware, utcnow
from app.models.entities import BehavioralAssessment, BehaviorEvent, Exam, ExamAttempt, IntegrityPolicy
from app.models.enums import EventType
from app.services.tab_away import tab_away_report

POLICY_VERSION = "demo-v1"
HEARTBEAT_GAP_SECONDS = 45.0

DEMO_RULES: list[dict[str, Any]] = [
    {
        "id": "TAB_AWAY_COUNT",
        "name": "Repeated exam-page hidden intervals",
        "enabled": True,
        "metric": "tab_away_events",
        "op": "gte",
        "threshold": 5,
        "unit": "intervals",
        "description": "Document-hidden intervals at or above this count generate a behavioral review alert. WINDOW_BLUR is not counted here.",
    },
    {
        "id": "TOTAL_AWAY_SECONDS",
        "name": "Total recorded time away from the exam page",
        "enabled": True,
        "metric": "total_away_seconds",
        "op": "gte",
        "threshold": 60,
        "unit": "seconds",
        "description": "Sum of complete and closed incomplete hidden intervals.",
    },
    {
        "id": "LONGEST_AWAY_SECONDS",
        "name": "Longest continuous away interval",
        "enabled": True,
        "metric": "longest_away_seconds",
        "op": "gte",
        "threshold": 30,
        "unit": "seconds",
        "description": "A single hidden interval at or above this duration.",
    },
    {
        "id": "HEARTBEAT_GAPS",
        "name": "Repeated heartbeat interruptions",
        "enabled": True,
        "metric": "heartbeat_gap_count",
        "op": "gte",
        "threshold": 2,
        "unit": "gaps",
        "description": "Gaps of 45 seconds or more between heartbeats. Gaps can mean sleep, network loss, crash, or tab closure.",
    },
    {
        "id": "COPY_PASTE",
        "name": "Observed copy or paste on the exam page",
        "enabled": True,
        "metric": "copy_paste_count",
        "op": "gte",
        "threshold": 1,
        "unit": "events",
        "description": "Occurrence counts only. Clipboard contents are never stored.",
    },
]


def default_policy_document() -> dict[str, Any]:
    return {
        "version": POLICY_VERSION,
        "name": "Demonstration review policy",
        "disclaimer": "Example local thresholds for teacher review. They are not validated cheating cut-offs and do not prove misconduct.",
        "rules": DEMO_RULES,
    }


def ensure_institution_policy(db: Session) -> IntegrityPolicy:
    row = (
        db.query(IntegrityPolicy)
        .filter(IntegrityPolicy.exam_id.is_(None), IntegrityPolicy.is_active.is_(True))
        .order_by(IntegrityPolicy.created_at.desc())
        .first()
    )
    if row:
        return row
    doc = default_policy_document()
    row = IntegrityPolicy(
        name=doc["name"],
        version=doc["version"],
        rules_json=json.dumps(doc),
        is_active=True,
        exam_id=None,
    )
    db.add(row)
    db.flush()
    return row


def policy_for_exam(db: Session, exam: Exam | None) -> dict[str, Any]:
    if exam and exam.integrity_policy_snapshot_json:
        try:
            return json.loads(exam.integrity_policy_snapshot_json)
        except json.JSONDecodeError:
            pass
    inst = ensure_institution_policy(db)
    return json.loads(inst.rules_json)


def snapshot_policy_on_publish(db: Session, exam: Exam) -> None:
    inst = ensure_institution_policy(db)
    exam.integrity_policy_snapshot_json = inst.rules_json


def _metric_value(metrics: dict[str, float | int | None], rule: dict[str, Any]) -> float:
    raw = metrics.get(rule["metric"])
    if raw is None:
        return 0.0
    return float(raw)


def _triggered(value: float, rule: dict[str, Any]) -> bool:
    if not rule.get("enabled", True):
        return False
    op = rule.get("op", "gte")
    threshold = float(rule["threshold"])
    if op == "gte":
        return value >= threshold
    if op == "gt":
        return value > threshold
    return False


def heartbeat_gap_count(events: list[BehaviorEvent]) -> tuple[int, list[dict[str, Any]]]:
    beats = sorted(
        [e for e in events if e.event_type == EventType.HEARTBEAT.value],
        key=lambda e: (optional_aware(e.client_timestamp), e.client_seq or 0),
    )
    gaps = []
    for prev, nxt in zip(beats, beats[1:]):
        a = optional_aware(prev.client_timestamp)
        b = optional_aware(nxt.client_timestamp)
        if a is None or b is None:
            continue
        delta = (b - a).total_seconds()
        if delta >= HEARTBEAT_GAP_SECONDS:
            gaps.append({"from": iso_utc(a), "to": iso_utc(b), "seconds": round(delta, 3)})
    return len(gaps), gaps


def evaluate_rules(policy: dict[str, Any], metrics: dict[str, Any], evidence: dict[str, Any] | None) -> list[dict[str, Any]]:
    alerts = []
    for rule in policy.get("rules") or []:
        value = _metric_value(metrics, rule)
        if not _triggered(value, rule):
            continue
        alerts.append(
            {
                "rule_id": rule["id"],
                "rule_name": rule["name"],
                "policy_version": policy.get("version"),
                "observed_value": value,
                "threshold": rule["threshold"],
                "unit": rule.get("unit"),
                "description": rule.get("description"),
                "evidence": evidence.get(rule["id"]) if evidence else None,
            }
        )
    return alerts


def assess_attempt(db: Session, attempt: ExamAttempt) -> BehavioralAssessment:
    policy = policy_for_exam(db, attempt.exam)
    events = list(attempt.events)
    away = tab_away_report(attempt, events)
    copy_n = sum(1 for e in events if e.event_type == EventType.COPY_EVENT.value)
    paste_n = sum(1 for e in events if e.event_type == EventType.PASTE_EVENT.value)
    gaps_n, gaps = heartbeat_gap_count(events)
    metrics = {
        "tab_away_events": away["tab_away_events"],
        "total_away_seconds": away["total_away_seconds"],
        "longest_away_seconds": away["longest_away_seconds"] or 0,
        "heartbeat_gap_count": gaps_n,
        "copy_paste_count": copy_n + paste_n,
    }
    evidence = {
        "TAB_AWAY_COUNT": {"intervals": away.get("intervals") or []},
        "TOTAL_AWAY_SECONDS": {"total_away_seconds": away["total_away_seconds"]},
        "LONGEST_AWAY_SECONDS": {"longest_away_seconds": away["longest_away_seconds"]},
        "HEARTBEAT_GAPS": {"gaps": gaps},
        "COPY_PASTE": {"copy_events": copy_n, "paste_events": paste_n},
    }
    alerts = evaluate_rules(policy, metrics, evidence)
    existing = db.query(BehavioralAssessment).filter(BehavioralAssessment.attempt_id == attempt.id).one_or_none()
    if existing is None:
        existing = BehavioralAssessment(
            attempt_id=attempt.id,
            policy_version=str(policy.get("version") or POLICY_VERSION),
            metrics_json="{}",
            alerts_json="[]",
        )
        db.add(existing)
        db.flush()
    existing.policy_version = str(policy.get("version") or POLICY_VERSION)
    existing.metrics_json = json.dumps(metrics)
    existing.alerts_json = json.dumps(alerts)
    existing.generated_at = utcnow()
    return existing


def serialize_assessment(row: BehavioralAssessment | None) -> dict[str, Any]:
    if row is None:
        return {"policy_version": None, "alerts": [], "metrics": {}, "generated_at": None, "triggered": False}
    alerts = json.loads(row.alerts_json or "[]")
    return {
        "policy_version": row.policy_version,
        "alerts": alerts,
        "metrics": json.loads(row.metrics_json or "{}"),
        "generated_at": iso_utc(row.generated_at),
        "triggered": bool(alerts),
        "reasons": [
            f"{item['rule_name']}: observed {item['observed_value']} (threshold {item['threshold']} {item.get('unit') or ''}).".strip()
            for item in alerts
        ],
    }
