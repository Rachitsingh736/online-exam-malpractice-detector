from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import require_teacher
from app.db.session import get_db
from app.models.entities import MlModelVersion, User

router = APIRouter(prefix="/teacher", tags=["ml"])


def _artifact_report() -> dict | None:
    metrics = settings.artifacts_path / "metrics.json"
    if metrics.exists():
        return json.loads(metrics.read_text())
    return None


@router.get("/ml-status")
def ml_status(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    model = (
        db.query(MlModelVersion)
        .filter(MlModelVersion.status == "ACTIVE")
        .order_by(MlModelVersion.trained_at.desc())
        .first()
    )
    report = _artifact_report()
    trained = model is not None or report is not None
    origin = None
    if model:
        origin = model.data_origin
    elif report:
        origin = report.get("data_origin")
    message = "Model not trained — behavioral summary available"
    if trained:
        message = "Experimental demo model; trained with simulated data; not real cheating evidence."
        if origin == "MOCK_CONSENTED_MIXED":
            message = "Experimental model trained with mixed consented/mock features. Not real cheating evidence."
    return {
        "trained": trained,
        "message": message,
        "selected_classifier": (model.selected_classifier if model else (report or {}).get("selected_classifier")),
        "threshold": (model.threshold if model else (report or {}).get("threshold")),
        "data_origin": origin,
        "trained_at": model.trained_at if model else None,
        "feature_version": model.feature_version if model else (report or {}).get("feature_version"),
    }


@router.get("/ml-insights")
def ml_insights(db: Session = Depends(get_db), teacher: User = Depends(require_teacher)):
    report = _artifact_report()
    model = (
        db.query(MlModelVersion)
        .filter(MlModelVersion.status == "ACTIVE")
        .order_by(MlModelVersion.trained_at.desc())
        .first()
    )
    pca_image = settings.artifacts_path / "pca_kmeans.png"
    cm_image = settings.artifacts_path / "confusion_matrices.png"
    if report is None and model is None:
        return {
            "available": False,
            "message": "No trained model yet. Run the offline training CLI to generate experimental metrics.",
        }
    return {
        "available": True,
        "disclaimer": (
            "All metrics below describe performance on simulated_suspicious proxy labels "
            "(or mixed experimental data). They are not real-world cheating-detection accuracy."
        ),
        "model": {
            "id": model.id if model else None,
            "selected_classifier": model.selected_classifier if model else report.get("selected_classifier"),
            "data_origin": model.data_origin if model else report.get("data_origin"),
            "trained_at": model.trained_at if model else None,
            "threshold": model.threshold if model else report.get("threshold"),
            "notes": model.notes if model else report.get("dataset_description"),
        },
        "report": report,
        "plot_data": json.loads((settings.artifacts_path / "plot_data.json").read_text())
        if (settings.artifacts_path / "plot_data.json").exists()
        else None,
        "charts": {
            "pca_kmeans": "/api/teacher/ml-assets/pca_kmeans.png" if pca_image.exists() else None,
            "confusion_matrices": "/api/teacher/ml-assets/confusion_matrices.png" if cm_image.exists() else None,
        },
    }


@router.get("/ml-assets/{name}")
def ml_asset(name: str, teacher: User = Depends(require_teacher)):
    allowed = {"pca_kmeans.png", "confusion_matrices.png", "plot_data.json", "metrics.json"}
    if name not in allowed:
        raise HTTPException(status_code=404, detail="Not found")
    path = settings.artifacts_path / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path)
