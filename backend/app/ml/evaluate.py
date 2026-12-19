from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

from app.ml.features import FEATURE_COLUMNS


def evaluate_heldout(artifact_dir: Path, csv: Path | None = None) -> dict:
    artifact = joblib.load(artifact_dir / "model.joblib")
    heldout = artifact_dir / "heldout_test.csv"
    if csv is not None:
        # Only evaluate rows that match saved test groups to avoid training-set leakage claims.
        splits = json.loads((artifact_dir / "splits.json").read_text())
        df = pd.read_csv(csv)
        df = df[df["participant_group_id"].astype(str).isin(splits["test_groups"])]
    else:
        if not heldout.exists():
            return {"error": "No held-out test file. Refusing to report test metrics on training rows."}
        df = pd.read_csv(heldout)
    if df.empty:
        return {"error": "Held-out evaluation set is empty"}
    X = df[FEATURE_COLUMNS]
    y = df["label"].astype(int)
    Xs = artifact["preprocess"].transform(X)
    scores = artifact["model"].predict_proba(Xs)[:, 1]
    pred = (scores >= artifact["threshold"]).astype(int)
    out = {
        "n": int(len(df)),
        "selected_classifier": artifact["selected_classifier"],
        "threshold": artifact["threshold"],
        "accuracy": float(accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "disclaimer": "Metrics describe simulated-label performance on the saved held-out groups only.",
    }
    if y.nunique() == 2:
        out["roc_auc"] = float(roc_auc_score(y, scores))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-dir", required=True)
    parser.add_argument("--csv", default=None)
    args = parser.parse_args()
    print(json.dumps(evaluate_heldout(Path(args.artifact_dir), Path(args.csv) if args.csv else None), indent=2))


if __name__ == "__main__":
    main()
