from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import utcnow
from app.ml.predict import load_active_artifact, predict_suspicion
from app.models.entities import AttemptFeature, BehaviorEvent, ExamAttempt, MlAttemptResult, MlModelVersion
from app.models.enums import EvidenceQuality, ScoringStatus
from app.services.evidence import assess_evidence_quality
from app.services.feature_engineering import observed_reasons

logger = logging.getLogger(__name__)


def score_attempt(db: Session, attempt: ExamAttempt, *, force: bool = False) -> MlAttemptResult:
    existing = db.query(MlAttemptResult).filter(MlAttemptResult.attempt_id == attempt.id).one_or_none()
    if existing and existing.scored_at and not force:
        return existing
    if existing is None:
        existing = MlAttemptResult(attempt_id=attempt.id, scoring_status=ScoringStatus.NOT_TRAINED.value)
        db.add(existing)
        db.flush()

    features = db.query(AttemptFeature).filter(AttemptFeature.attempt_id == attempt.id).one_or_none()
    raw = {}
    ml_features = {}
    if features:
        payload = json.loads(features.features_json)
        raw = payload.get("raw", {})
        ml_features = payload.get("ml", {})
    events = db.query(BehaviorEvent).filter(BehaviorEvent.attempt_id == attempt.id).all()
    n_questions = int(raw.get("n_questions") or len(attempt.questions) or 1)
    evidence = assess_evidence_quality(raw, events, n_questions)
    reasons = observed_reasons(raw)
    existing.evidence_quality = evidence["quality"]
    existing.evidence_json = json.dumps(evidence)

    model = (
        db.query(MlModelVersion)
        .filter(MlModelVersion.status == "ACTIVE")
        .order_by(MlModelVersion.trained_at.desc())
        .first()
    )
    artifact = None
    load_failed = False
    try:
        if model:
            artifact = load_active_artifact(Path(model.artifact_path))
            if artifact is None:
                logger.error("Active model artifact is missing")
        elif os.environ.get("ML_ALLOW_DISK_ARTIFACTS", "1") != "0" and settings.artifacts_path.exists():
            artifact = load_active_artifact(settings.artifacts_path)
    except Exception:
        # A damaged local model must never prevent academic grading.
        logger.error("Could not read the local ML artifact")
        load_failed = True

    if artifact is None:
        existing.model_version_id = model.id if model else None
        existing.score = None
        existing.review_flag = None
        existing.inference_proba = None
        existing.classifier_name = None
        existing.threshold_used = None
        existing.explanation_json = None
        existing.observed_reasons_json = json.dumps(reasons)
        existing.scored_at = utcnow()
        existing.scoring_status = ScoringStatus.FAILED.value if load_failed else ScoringStatus.NOT_TRAINED.value
        return existing

    if not ml_features:
        existing.scoring_status = ScoringStatus.INSUFFICIENT_DATA.value
        existing.score = None
        existing.review_flag = None
        existing.inference_proba = None
        existing.observed_reasons_json = json.dumps(reasons)
        existing.scored_at = utcnow()
        return existing

    try:
        result = predict_suspicion(artifact, ml_features)
        existing.score = result["score"]
        existing.inference_proba = result["raw_model_output"]
        existing.classifier_name = result["classifier"]
        existing.threshold_used = result["threshold"]
        existing.model_version_id = model.id if model else None
        existing.explanation_json = json.dumps(
            {
                "method": "standardized_feature_values",
                "disclaimer": result["label_meaning"],
                "top_features": result["standardized_features"][:6],
                "all_features": result["standardized_features"],
                "feature_version": features.feature_version if features else None,
            }
        )
        if model and model.version_label:
            existing.model_version_label = model.version_label
        elif model:
            existing.model_version_label = f"{model.selected_classifier}-{model.id[:8]}"
        else:
            existing.model_version_label = "Legacy model — version unavailable"
        existing.observed_reasons_json = json.dumps(reasons)
        existing.scored_at = utcnow()
        existing.scoring_status = ScoringStatus.SUCCESS.value
        if evidence["quality"] != EvidenceQuality.SUFFICIENT.value:
            existing.review_flag = None
        else:
            existing.review_flag = result["flag"]
    except Exception:
        logger.exception("Inference failed for attempt %s", attempt.id)
        existing.score = None
        existing.review_flag = None
        existing.inference_proba = None
        existing.observed_reasons_json = json.dumps(reasons)
        existing.scored_at = utcnow()
        existing.scoring_status = ScoringStatus.FAILED.value
    return existing
