from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    silhouette_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.calibration import CalibratedClassifierCV
from sklearn.svm import SVC

from app.core.config import settings
from app.ml.features import FEATURE_COLUMNS

MIN_SAMPLES = 40


def _metrics(y_true, y_pred, y_score=None) -> dict:
    out = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "support_positive": int(np.sum(np.array(y_true) == 1)),
        "support_negative": int(np.sum(np.array(y_true) == 0)),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
    }
    if y_score is not None and len(np.unique(y_true)) == 2:
        try:
            out["roc_auc"] = float(roc_auc_score(y_true, y_score))
        except ValueError:
            out["roc_auc"] = None
    else:
        out["roc_auc"] = None
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    out["false_positive_rate"] = float(fp / (fp + tn)) if (fp + tn) else 0.0
    return out


def grouped_splits(df: pd.DataFrame, seed: int = 42):
    groups = df["participant_group_id"].astype(str)
    if groups.nunique() < 4 or len(df) < MIN_SAMPLES:
        raise ValueError("INSUFFICIENT_DATA: not enough grouped samples for a valid split")
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    train_val_idx, test_idx = next(gss.split(df, df["label"], groups))
    train_val = df.iloc[train_val_idx].reset_index(drop=True)
    test = df.iloc[test_idx].reset_index(drop=True)
    gss2 = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed + 1)
    try:
        tr_idx, va_idx = next(gss2.split(train_val, train_val["label"], train_val["participant_group_id"]))
    except ValueError as exc:
        raise ValueError("INSUFFICIENT_DATA: could not form validation split without group leakage") from exc
    train = train_val.iloc[tr_idx].reset_index(drop=True)
    val = train_val.iloc[va_idx].reset_index(drop=True)
    if train["label"].nunique() < 2 or val["label"].nunique() < 2:
        raise ValueError("INSUFFICIENT_DATA: a split is missing a class")
    return train, val, test


def _scores(model, X):
    if hasattr(model, "predict_proba"):
        return model.predict_proba(X)[:, 1]
    if hasattr(model, "decision_function"):
        raw = model.decision_function(X)
        # min-max on current batch is not used for threshold selection on test
        return raw
    return model.predict(X).astype(float)


def select_threshold(y_true, scores) -> float:
    y_true = np.asarray(y_true)
    scores = np.asarray(scores)
    # Prefer high precision to reduce unwarranted flags; scan unique scores.
    candidates = np.unique(np.quantile(scores, np.linspace(0.2, 0.9, 15)))
    best_t = float(np.median(scores))
    best_key = (-1.0, -1.0)
    for t in candidates:
        pred = (scores >= t).astype(int)
        prec = precision_score(y_true, pred, zero_division=0)
        rec = recall_score(y_true, pred, zero_division=0)
        fpr = _metrics(y_true, pred)["false_positive_rate"]
        key = (prec - fpr, rec)
        if key > best_key:
            best_key = key
            best_t = float(t)
    return best_t


def train_from_csv(csv_path: Path, out_dir: Path, seed: int = 42) -> dict:
    df = pd.read_csv(csv_path)
    missing = [c for c in FEATURE_COLUMNS + ["label", "participant_group_id"] if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    input_count = len(df)
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=FEATURE_COLUMNS + ["label"])
    if df["participant_group_id"].isna().any() or not df["label"].isin([0, 1]).all():
        raise ValueError("Use complete participant group IDs and binary labels")
    origins = df["data_origin"].fillna("UNSPECIFIED").astype(str) if "data_origin" in df else pd.Series(["UNSPECIFIED"] * len(df))
    origin_counts = {name: int(count) for name, count in origins.value_counts().items()}
    train, val, test = grouped_splits(df, seed=seed)
    X_train, y_train = train[FEATURE_COLUMNS], train["label"].astype(int)
    X_val, y_val = val[FEATURE_COLUMNS], val["label"].astype(int)
    X_test, y_test = test[FEATURE_COLUMNS], test["label"].astype(int)

    preprocess = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    X_train_s = preprocess.fit_transform(X_train)
    X_val_s = preprocess.transform(X_val)
    X_test_s = preprocess.transform(X_test)

    pca = PCA(n_components=2, random_state=seed)
    train_pca = pca.fit_transform(X_train_s)
    val_pca = pca.transform(X_val_s)

    kmeans = KMeans(n_clusters=2, random_state=seed, n_init=10)
    train_clusters = kmeans.fit_predict(X_train_s)
    silhouette = None
    if len(np.unique(train_clusters)) > 1 and len(X_train_s) > 4:
        silhouette = float(silhouette_score(X_train_s, train_clusters))

    rf_grid = [
        {"n_estimators": 120, "max_depth": 4, "min_samples_leaf": 3},
        {"n_estimators": 200, "max_depth": 6, "min_samples_leaf": 2},
        {"n_estimators": 160, "max_depth": None, "min_samples_leaf": 4},
    ]
    best_rf = None
    best_rf_f1 = -1.0
    for params in rf_grid:
        rf = RandomForestClassifier(random_state=seed, class_weight="balanced", **params)
        rf.fit(X_train_s, y_train)
        pred = rf.predict(X_val_s)
        f1 = f1_score(y_val, pred, zero_division=0)
        if f1 > best_rf_f1:
            best_rf_f1 = f1
            best_rf = rf
    assert best_rf is not None

    svm_grid = [
        {"C": 0.5, "kernel": "rbf", "gamma": "scale"},
        {"C": 1.0, "kernel": "rbf", "gamma": "scale"},
        {"C": 2.0, "kernel": "linear"},
    ]
    best_svm = None
    best_svm_f1 = -1.0
    for params in svm_grid:
        base = SVC(class_weight="balanced", random_state=seed, **params)
        svm = CalibratedClassifierCV(base, ensemble=False, cv=3)
        svm.fit(X_train_s, y_train)
        pred = svm.predict(X_val_s)
        f1 = f1_score(y_val, pred, zero_division=0)
        if f1 > best_svm_f1:
            best_svm_f1 = f1
            best_svm = svm
    assert best_svm is not None

    rf_val_scores = best_rf.predict_proba(X_val_s)[:, 1]
    svm_val_scores = best_svm.predict_proba(X_val_s)[:, 1]
    rf_t = select_threshold(y_val, rf_val_scores)
    svm_t = select_threshold(y_val, svm_val_scores)
    rf_val = _metrics(y_val, (rf_val_scores >= rf_t).astype(int), rf_val_scores)
    svm_val = _metrics(y_val, (svm_val_scores >= svm_t).astype(int), svm_val_scores)

    # Choose classifier on validation: higher precision then lower FPR then F1.
    def rank(m):
        return (m["precision"], -m["false_positive_rate"], m["f1"])

    if rank(rf_val) >= rank(svm_val):
        selected = "RF"
        model = best_rf
        threshold = rf_t
        val_metrics = rf_val
    else:
        selected = "SVM"
        model = best_svm
        threshold = svm_t
        val_metrics = svm_val

    rf_test_scores = best_rf.predict_proba(X_test_s)[:, 1]
    svm_test_scores = best_svm.predict_proba(X_test_s)[:, 1]
    rf_test = _metrics(y_test, (rf_test_scores >= rf_t).astype(int), rf_test_scores)
    svm_test = _metrics(y_test, (svm_test_scores >= svm_t).astype(int), svm_test_scores)
    selected_test = rf_test if selected == "RF" else svm_test

    out_dir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.scatter(train_pca[:, 0], train_pca[:, 1], c=train_clusters, cmap="coolwarm", alpha=0.75, s=28)
    ax.set_title("Training data by K-Means cluster")
    ax.set_xlabel("PC1")
    ax.set_ylabel("PC2")
    fig.tight_layout()
    fig.savefig(out_dir / "pca_kmeans.png", dpi=140)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6))
    for ax, title, matrix in [
        (axes[0], "Random Forest · test set", rf_test["confusion_matrix"]),
        (axes[1], "Calibrated SVM · test set", svm_test["confusion_matrix"]),
    ]:
        ax.imshow(matrix, cmap="Blues")
        ax.set_title(title)
        for (i, j), value in np.ndenumerate(matrix):
            ax.text(j, i, str(value), ha="center", va="center", fontsize=14,
                    color="white" if value > np.max(matrix) * 0.65 else "#15253a")
        ax.set_xticks([0, 1], ["pred 0", "pred 1"])
        ax.set_yticks([0, 1], ["true 0", "true 1"])
    fig.tight_layout()
    fig.savefig(out_dir / "confusion_matrices.png", dpi=140)
    plt.close(fig)

    split_ids = {
        "train_groups": sorted(train["participant_group_id"].astype(str).unique().tolist()),
        "val_groups": sorted(val["participant_group_id"].astype(str).unique().tolist()),
        "test_groups": sorted(test["participant_group_id"].astype(str).unique().tolist()),
    }
    importances = {
        name: float(val) for name, val in zip(FEATURE_COLUMNS, best_rf.feature_importances_)
    }

    report = {
        "data_origin": next(iter(origin_counts)) if len(origin_counts) == 1 else "MIXED",
        "origin_counts": origin_counts,
        "n_input": input_count,
        "n_dropped": input_count - len(df),
        "n_groups": int(df["participant_group_id"].nunique()),
        "label_counts": {str(int(label)): int(count) for label, count in df["label"].value_counts().items()},
        "dataset_description": (
            "Experimental synthetic/demo behavioral features. Positive class = simulated_suspicious proxy, "
            "not verified cheating. Metrics are not real-world malpractice-detection accuracy."
        ),
        "feature_version": "v1",
        "feature_columns": FEATURE_COLUMNS,
        "selected_classifier": selected,
        "threshold": threshold,
        "threshold_rule": "Validation scan maximizing precision minus FPR, then recall. Not a 0.5 default.",
        "pca_explained_variance_ratio": pca.explained_variance_ratio_.tolist(),
        "kmeans_cluster_sizes": np.bincount(train_clusters).tolist(),
        "kmeans_silhouette": silhouette,
        "kmeans_note": "Cluster IDs are arbitrary and are not normal/suspicious ground truth.",
        "validation": {"RF": rf_val, "SVM": svm_val, "selected": val_metrics},
        "test": {"RF": rf_test, "SVM": svm_test, "selected": selected_test},
        "rf_feature_importances": importances,
        "splits": split_ids,
        "n_train": int(len(train)),
        "n_val": int(len(val)),
        "n_test": int(len(test)),
        "seed": seed,
    }
    artifact = {
        "preprocess": preprocess,
        "model": model,
        "selected_classifier": selected,
        "threshold": threshold,
        "feature_columns": FEATURE_COLUMNS,
        "feature_version": "v1",
        "report": report,
        "rf": best_rf,
        "svm": best_svm,
        "pca": pca,
        "kmeans": kmeans,
    }
    with tempfile.TemporaryDirectory(dir=out_dir) as temp:
        staging = Path(temp) / "model.joblib"
        joblib.dump(artifact, staging)
        staging.replace(out_dir / "model.joblib")
    (out_dir / "metrics.json").write_text(json.dumps(report, indent=2))
    (out_dir / "splits.json").write_text(json.dumps(split_ids, indent=2))
    test.assign(split="test").to_csv(out_dir / "heldout_test.csv", index=False)
    val.assign(split="val").to_csv(out_dir / "heldout_val.csv", index=False)

    def _curve(y, scores):
        fpr, tpr, _ = roc_curve(y, scores)
        p, r, _ = precision_recall_curve(y, scores)
        return {
            "roc": [{"fpr": float(a), "tpr": float(b)} for a, b in zip(fpr, tpr)],
            "pr": [{"precision": float(a), "recall": float(b)} for a, b in zip(p, r)],
        }

    plot_data = {
        "disclaimer": report["dataset_description"],
        "pca_points": [
            {"x": float(xy[0]), "y": float(xy[1]), "cluster": int(cl), "label": int(lb)}
            for xy, cl, lb in zip(train_pca, train_clusters, y_train)
        ],
        "pca_variance": report["pca_explained_variance_ratio"],
        "kmeans_sizes": report["kmeans_cluster_sizes"],
        "kmeans_silhouette": silhouette,
        "feature_importances": importances,
        "feature_columns": FEATURE_COLUMNS,
        "rf_curves": _curve(y_test, rf_test_scores),
        "svm_curves": _curve(y_test, svm_test_scores),
        "feature_distributions": {
            name: {
                "normal": train.loc[train["label"] == 0, name].astype(float).quantile([0.25, 0.5, 0.75]).tolist(),
                "simulated_suspicious": train.loc[train["label"] == 1, name].astype(float).quantile([0.25, 0.5, 0.75]).tolist(),
            }
            for name in FEATURE_COLUMNS
        },
    }
    (out_dir / "plot_data.json").write_text(json.dumps(plot_data))
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True)
    parser.add_argument("--out-dir", default=str(settings.artifacts_path))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = train_from_csv(Path(args.csv), Path(args.out_dir), seed=args.seed)
    print(json.dumps({"selected": report["selected_classifier"], "validation_f1": report["validation"]["selected"]["f1"]}, indent=2))


if __name__ == "__main__":
    main()
