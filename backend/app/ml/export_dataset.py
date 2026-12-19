from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.ml.features import FEATURE_COLUMNS
from app.models.entities import AttemptFeature, ExamAttempt, User
from app.models.enums import AttemptStatus


def export_features(db: Session) -> pd.DataFrame:
    rows = []
    features = db.query(AttemptFeature).all()
    for feat in features:
        attempt = db.get(ExamAttempt, feat.attempt_id)
        if attempt is None or attempt.status == AttemptStatus.IN_PROGRESS.value:
            continue
        student = db.get(User, attempt.student_id)
        payload = json.loads(feat.features_json)
        ml = payload.get("ml", {})
        row = {name: ml.get(name) for name in FEATURE_COLUMNS}
        row["participant_group_id"] = student.id if student else attempt.student_id
        row["scenario_group_id"] = "consented_or_live_attempt"
        row["data_origin"] = "MOCK_CONSENTED_MIXED"
        row["label"] = ""  # unlabeled live data; not used as cheating ground truth
        row["attempt_id"] = attempt.id
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(settings.data_path / "consented_mock_features.csv"))
    args = parser.parse_args()
    db = SessionLocal()
    try:
        df = export_features(db)
    finally:
        db.close()
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"Wrote {len(df)} rows to {path}")


if __name__ == "__main__":
    main()
