from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..feature_columns import FEATURE_COLUMNS
from ..features import StatefulFeatureProcessor
from ..models import Transaction


def _evaluate(labels: list[int], probabilities) -> tuple[float, float]:
    if len(set(labels)) < 2:
        return 0.0, 0.0
    return float(roc_auc_score(labels, probabilities)), float(average_precision_score(labels, probabilities))


def train(events_path: Path, artifact_dir: Path) -> dict[str, float | str]:
    rows = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    transactions = [Transaction.from_dict(row["transaction"] if "transaction" in row else row) for row in rows]
    ordered = sorted(zip(rows, transactions), key=lambda item: item[1].event_time)
    processor = StatefulFeatureProcessor()
    feature_rows: list[dict[str, object]] = []
    labels: list[int] = []
    for row, transaction in ordered:
        features = processor.process(transaction)
        if features is not None and "label" in row:
            feature_rows.append(features.to_dict())
            labels.append(int(row["label"]))
    if len(set(labels)) < 2:
        raise ValueError("training data must contain both fraud and non-fraud labels")

    frame = pd.DataFrame(feature_rows)
    split_index = max(1, int(len(frame) * 0.8))
    train_frame = frame.iloc[:split_index]
    train_labels = labels[:split_index]
    eval_frame = frame.iloc[split_index:]
    eval_labels = labels[split_index:]
    if len(set(train_labels)) < 2:
        train_frame = frame
        train_labels = labels
    if len(eval_frame) == 0 or len(set(eval_labels)) < 2:
        eval_frame = frame
        eval_labels = labels

    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, class_weight="balanced"))
    model.fit(train_frame[FEATURE_COLUMNS], train_labels)
    probabilities = model.predict_proba(eval_frame[FEATURE_COLUMNS])[:, 1]
    roc_auc, average_precision = _evaluate(eval_labels, probabilities)
    metrics = {
        "model_version": "logistic-v1",
        "rows": float(len(frame)),
        "train_rows": float(len(train_frame)),
        "evaluation_rows": float(len(eval_frame)),
        "roc_auc": roc_auc,
        "average_precision": average_precision,
        "split_strategy": "event_time_ordered_80_20_with_small_sample_fallback",
    }
    artifact_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifact_dir / "model.joblib"
    joblib.dump(model, model_path)
    model_sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest()
    metrics["model_sha256"] = model_sha256
    (artifact_dir / "training_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    (artifact_dir / "manifest.json").write_text(json.dumps({"model_version": "logistic-v1", "feature_columns": FEATURE_COLUMNS, "sha256": model_sha256}, indent=2) + "\n", encoding="utf-8")
    return metrics


def write_merged_training_events(lines: list[str], replay_dir: Path) -> Path:
    """Materialize base events + feedback labels as one training file."""
    merged_path = replay_dir / "training_events_merged.jsonl"
    merged_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return merged_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("events_path", type=Path)
    parser.add_argument("--artifact-dir", type=Path, default=Path("artifacts/model"))
    parser.add_argument(
        "--replay-dir",
        type=Path,
        default=None,
        help="Optional replay dir; rows from its labeled.jsonl (feedback labels) are appended to the training events",
    )
    args = parser.parse_args()

    events_path = args.events_path
    if args.replay_dir is not None:
        extra = args.replay_dir / "labeled.jsonl"
        if extra.exists():
            merged = [
                line
                for source in (args.events_path, extra)
                for line in source.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            print(f"merged {len(merged)} training rows from {args.events_path} and {extra}")
            events_path = write_merged_training_events(merged, args.replay_dir)
        else:
            print(f"no labeled.jsonl in {args.replay_dir}; training on {args.events_path} only")
    print(train(events_path, args.artifact_dir))


if __name__ == "__main__":
    main()
