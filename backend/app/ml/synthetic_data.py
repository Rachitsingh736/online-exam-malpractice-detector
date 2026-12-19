from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from app.core.config import settings
from app.ml.features import FEATURE_COLUMNS, METADATA_COLUMNS


def _clip(row: dict) -> dict:
    row["idle_time_ratio"] = float(np.clip(row["idle_time_ratio"], 0, 1))
    row["rapid_answer_ratio"] = float(np.clip(row["rapid_answer_ratio"], 0, 1))
    row["completion_time_ratio"] = float(np.clip(row["completion_time_ratio"], 0.05, 1))
    row["avg_active_question_time_sec"] = float(max(row["avg_active_question_time_sec"], 1.0))
    for key in FEATURE_COLUMNS:
        row[key] = float(max(row[key], 0.0))
    return row


def generate_synthetic_dataframe(n_normal: int = 80, n_suspicious: int = 80, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    # Normal mock-like sessions: modest visibility changes, reasonable dwell, some idle.
    for i in range(n_normal):
        group = f"cohort_{i % 10}"
        row = {
            "tab_switch_per_question": rng.gamma(1.2, 0.15),
            "focus_loss_per_question": rng.gamma(1.1, 0.12),
            "avg_active_question_time_sec": rng.normal(42, 12),
            "idle_time_ratio": rng.beta(2, 8),
            "answer_change_per_question": rng.gamma(1.4, 0.18),
            "navigation_backtracks_per_question": rng.gamma(1.5, 0.2),
            "question_visit_ratio": rng.normal(1.2, 0.25),
            "rapid_answer_ratio": rng.beta(1.5, 8),
            "copy_event_per_question": rng.binomial(1, 0.08) * rng.random() * 0.3,
            "paste_event_per_question": rng.binomial(1, 0.1) * rng.random() * 0.25,
            "completion_time_ratio": rng.beta(5, 3),
            "participant_group_id": group,
            "scenario_group_id": "normal_mock",
            "data_origin": "DEMO_SYNTHETIC",
            "label": 0,
        }
        rows.append(_clip(row))

    scenarios = [
        "elevated_visibility",
        "rapid_completion",
        "rapid_navigation",
        "many_revisions",
        "mixed_overlap",
    ]
    for i in range(n_suspicious):
        scenario = scenarios[i % len(scenarios)]
        group = f"cohort_{i % 10}"
        if scenario == "elevated_visibility":
            row = {
                "tab_switch_per_question": rng.normal(1.6, 0.35),
                "focus_loss_per_question": rng.normal(1.3, 0.3),
                "avg_active_question_time_sec": rng.normal(28, 10),
                "idle_time_ratio": rng.beta(2, 5),
                "answer_change_per_question": rng.gamma(1.6, 0.2),
                "navigation_backtracks_per_question": rng.gamma(1.8, 0.25),
                "question_visit_ratio": rng.normal(1.6, 0.3),
                "rapid_answer_ratio": rng.beta(2, 4),
                "copy_event_per_question": rng.gamma(1.2, 0.15),
                "paste_event_per_question": rng.gamma(1.3, 0.18),
                "completion_time_ratio": rng.beta(3, 3),
            }
        elif scenario == "rapid_completion":
            row = {
                "tab_switch_per_question": rng.gamma(1.4, 0.2),
                "focus_loss_per_question": rng.gamma(1.2, 0.18),
                "avg_active_question_time_sec": rng.normal(8, 3),
                "idle_time_ratio": rng.beta(1.2, 8),
                "answer_change_per_question": rng.gamma(1.1, 0.1),
                "navigation_backtracks_per_question": rng.gamma(1.2, 0.15),
                "question_visit_ratio": rng.normal(1.05, 0.15),
                "rapid_answer_ratio": rng.beta(6, 2),
                "copy_event_per_question": rng.gamma(1.4, 0.2),
                "paste_event_per_question": rng.gamma(1.5, 0.22),
                "completion_time_ratio": rng.beta(2, 6),
            }
        elif scenario == "rapid_navigation":
            row = {
                "tab_switch_per_question": rng.gamma(1.5, 0.25),
                "focus_loss_per_question": rng.gamma(1.4, 0.2),
                "avg_active_question_time_sec": rng.normal(18, 7),
                "idle_time_ratio": rng.beta(2, 6),
                "answer_change_per_question": rng.gamma(1.3, 0.2),
                "navigation_backtracks_per_question": rng.normal(1.8, 0.4),
                "question_visit_ratio": rng.normal(2.4, 0.4),
                "rapid_answer_ratio": rng.beta(3, 3),
                "copy_event_per_question": rng.gamma(1.1, 0.12),
                "paste_event_per_question": rng.gamma(1.1, 0.12),
                "completion_time_ratio": rng.beta(3, 4),
            }
        elif scenario == "many_revisions":
            row = {
                "tab_switch_per_question": rng.gamma(1.6, 0.22),
                "focus_loss_per_question": rng.gamma(1.3, 0.2),
                "avg_active_question_time_sec": rng.normal(30, 9),
                "idle_time_ratio": rng.beta(2, 5),
                "answer_change_per_question": rng.normal(1.7, 0.4),
                "navigation_backtracks_per_question": rng.normal(1.4, 0.3),
                "question_visit_ratio": rng.normal(1.8, 0.3),
                "rapid_answer_ratio": rng.beta(2, 4),
                "copy_event_per_question": rng.gamma(1.2, 0.2),
                "paste_event_per_question": rng.gamma(1.2, 0.2),
                "completion_time_ratio": rng.beta(4, 3),
            }
        else:
            # mixed overlap: some features near normal, others elevated
            row = {
                "tab_switch_per_question": rng.normal(0.9, 0.35),
                "focus_loss_per_question": rng.normal(0.8, 0.3),
                "avg_active_question_time_sec": rng.normal(24, 14),
                "idle_time_ratio": rng.beta(3, 5),
                "answer_change_per_question": rng.normal(0.9, 0.4),
                "navigation_backtracks_per_question": rng.normal(1.0, 0.45),
                "question_visit_ratio": rng.normal(1.7, 0.45),
                "rapid_answer_ratio": rng.beta(3, 4),
                "copy_event_per_question": rng.gamma(1.6, 0.25),
                "paste_event_per_question": rng.gamma(1.6, 0.25),
                "completion_time_ratio": rng.beta(3, 3),
            }
        row.update(
            {
                "participant_group_id": group,
                "scenario_group_id": scenario,
                "data_origin": "DEMO_SYNTHETIC",
                "label": 1,
            }
        )
        rows.append(_clip(row))

    df = pd.DataFrame(rows)
    # Controlled overlap so classifiers cannot rely on one trivial cutoff.
    mix_idx = rng.choice(df.index, size=max(24, len(df) // 5), replace=False)
    for idx in mix_idx:
        df.loc[idx, "tab_switch_per_question"] = float(rng.uniform(0.2, 1.4))
        df.loc[idx, "rapid_answer_ratio"] = float(rng.uniform(0.05, 0.7))
        df.loc[idx, "idle_time_ratio"] = float(rng.uniform(0.05, 0.45))
        df.loc[idx, "copy_event_per_question"] = float(rng.uniform(0.0, 0.4))
        df.loc[idx, "avg_active_question_time_sec"] = float(rng.uniform(10, 50))
    return df[FEATURE_COLUMNS + METADATA_COLUMNS]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate labelled synthetic behavioral demo data")
    parser.add_argument("--out", default=str(settings.data_path / "demo_behavior.csv"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-normal", type=int, default=80)
    parser.add_argument("--n-suspicious", type=int, default=80)
    args = parser.parse_args()
    df = generate_synthetic_dataframe(args.n_normal, args.n_suspicious, args.seed)
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    print(f"Wrote {len(df)} rows to {path}")


if __name__ == "__main__":
    main()
