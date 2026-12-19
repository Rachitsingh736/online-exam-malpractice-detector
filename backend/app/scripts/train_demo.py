from __future__ import annotations

import json

from app.core.config import settings
from app.db.session import SessionLocal
from app.ml.synthetic_data import generate_synthetic_dataframe
from app.ml.train import train_from_csv
from app.models.entities import MlModelVersion
from app.core.security import utcnow


def main() -> None:
    if settings.environment not in {"development", "test"}:
        raise SystemExit("Demo training requires a disposable development or test database.")
    settings.data_path.mkdir(parents=True, exist_ok=True)
    settings.artifacts_path.mkdir(parents=True, exist_ok=True)
    csv_path = settings.data_path / "demo_behavior.csv"
    generate_synthetic_dataframe(seed=42).to_csv(csv_path, index=False)
    report = train_from_csv(csv_path, settings.artifacts_path, seed=42)
    db = SessionLocal()
    try:
        db.query(MlModelVersion).update({MlModelVersion.status: "ARCHIVED"})
        db.add(
            MlModelVersion(
                trained_at=utcnow(),
                selected_classifier=report["selected_classifier"],
                dataset_description=report["dataset_description"],
                data_origin=report["data_origin"],
                feature_version=report["feature_version"],
                artifact_path=str(settings.artifacts_path),
                validation_metrics_json=json.dumps(report["validation"]),
                test_metrics_json=json.dumps(report["test"]),
                threshold=float(report["threshold"]),
                status="ACTIVE",
                notes="Experimental demo model trained on simulated labels.",
            )
        )
        db.commit()
    finally:
        db.close()
    print("Training complete. Selected:", report["selected_classifier"])
    print("Validation F1:", report["validation"]["selected"]["f1"])
    print("Test F1:", report["test"]["selected"]["f1"])


if __name__ == "__main__":
    main()
