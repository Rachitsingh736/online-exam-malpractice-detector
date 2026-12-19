from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

import joblib
import numpy as np

from app.ml.features import FEATURE_COLUMNS


def load_active_artifact(path: Path) -> Optional[dict]:
    joblib_path = path / "model.joblib" if path.is_dir() else path
    if not joblib_path.is_file() or joblib_path.suffix not in {".joblib", ".pkl"}:
        return None
    info = joblib_path.stat()
    return _load_version(joblib_path.resolve(), info.st_mtime_ns, info.st_size, info.st_ino)


@lru_cache(maxsize=2)
def _load_version(path: Path, mtime_ns: int, size: int, inode: int) -> dict:
    """Include file identity in the cache key so replacing a model refreshes it."""
    return joblib.load(path)


def predict_suspicion(artifact: dict, features: dict) -> dict:
    columns = list(artifact.get("feature_columns", FEATURE_COLUMNS))
    vector = []
    for name in columns:
        if name not in features:
            raise ValueError("feature schema mismatch")
        vector.append(float(features[name]))
    X = np.array([vector], dtype=float)
    Xs = artifact["preprocess"].transform(X)
    model = artifact["model"]
    proba = float(model.predict_proba(Xs)[0, 1])
    score = float(np.clip(proba * 100.0, 0, 100))
    threshold = float(artifact["threshold"])
    flag = proba >= threshold
    scaled = Xs[0].tolist()
    z_ranked = sorted(
        (
            {
                "feature": name,
                "raw_value": float(raw),
                "standardized_value": round(float(z), 4),
                "note": "z-score versus the training distribution after impute+scale; not a causal SHAP value",
            }
            for name, raw, z in zip(columns, vector, scaled)
        ),
        key=lambda row: abs(row["standardized_value"]),
        reverse=True,
    )
    return {
        "score": round(score, 2),
        "flag": bool(flag),
        "raw_model_output": proba,
        "classifier": artifact["selected_classifier"],
        "threshold": threshold,
        "feature_columns": columns,
        "standardized_features": z_ranked,
        "label_meaning": "similarity to simulated_suspicious training labels, not probability of cheating",
    }
