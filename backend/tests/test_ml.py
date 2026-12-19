from pathlib import Path

from app.ml.synthetic_data import generate_synthetic_dataframe
from app.ml.train import grouped_splits, train_from_csv


def test_grouped_splits_no_overlap(tmp_path: Path):
    df = generate_synthetic_dataframe(n_normal=40, n_suspicious=40, seed=7)
    train, val, test = grouped_splits(df, seed=7)
    tr = set(train["participant_group_id"])
    va = set(val["participant_group_id"])
    te = set(test["participant_group_id"])
    assert tr.isdisjoint(va)
    assert tr.isdisjoint(te)
    assert va.isdisjoint(te)


def test_train_writes_metrics(tmp_path: Path):
    csv_path = tmp_path / "demo.csv"
    generate_synthetic_dataframe(n_normal=50, n_suspicious=50, seed=3).to_csv(csv_path, index=False)
    out = tmp_path / "art"
    report = train_from_csv(csv_path, out, seed=3)
    assert (out / "model.joblib").exists()
    assert (out / "heldout_test.csv").exists()
    assert report["selected_classifier"] in {"RF", "SVM"}
    assert "false_positive_rate" in report["validation"]["selected"]
    assert 0.0 <= float(report["threshold"]) <= 1.0
    assert report["n_input"] == 100 and report["n_dropped"] == 0
    assert report["label_counts"] == {"0": 50, "1": 50}
    assert report["origin_counts"] == {"DEMO_SYNTHETIC": 100}
    assert sum(report[key] for key in ("n_train", "n_val", "n_test")) == 100
    for metrics in report["test"].values():
        assert sum(map(sum, metrics["confusion_matrix"])) == report["n_test"]
    # grades must not appear as features
    assert "obtained_marks" not in report["feature_columns"]
