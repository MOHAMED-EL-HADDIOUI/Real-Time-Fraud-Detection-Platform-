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


def _threshold_diagnostics(labels: list[int], probabilities) -> dict[str, object] | None:
    """Best-F1 operating point on the held-out split plus its confusion matrix."""
    if len(labels) == 0 or len(set(labels)) < 2:
        return None
    best = {"f1": -1.0, "threshold": 0.5}
    for candidate in sorted(set(probabilities)):
        predictions = [int(p >= candidate) for p in probabilities]
        tp = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 1 and yhat == 1)
        fp = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 0 and yhat == 1)
        fn = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 1 and yhat == 0)
        f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
        if f1 > best["f1"]:
            best = {"f1": f1, "threshold": float(candidate)}
    threshold = float(best["threshold"])
    predictions = [int(p >= threshold) for p in probabilities]
    tp = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 1 and yhat == 1)
    fp = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 0 and yhat == 1)
    tn = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 0 and yhat == 0)
    fn = sum(1 for y, yhat in zip(labels, predictions, strict=True) if y == 1 and yhat == 0)
    return {
        "best_f1_threshold": round(threshold, 6),
        "f1_at_threshold": round(float(best["f1"]), 6),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
    }


def _fairness_report(
    groups: list[str],
    labels: list[int],
    probabilities,
    threshold: float,
    column: str = "country",
    min_support: int = 20,
) -> dict[str, object]:
    """Per-group error/selection rates on the held-out split.

    Surfaces disparate impact across a categorical attribute (default:
    transaction country) so retraining reviews see it instead of only an
    aggregate ROC-AUC. Groups below ``min_support`` are reported but excluded
    from the disparity ratios, which are unstable at small support.
    """
    predictions = [int(p >= threshold) for p in probabilities]
    by_group: dict[str, list[int]] = {}
    for group, label, prediction in zip(groups, labels, predictions, strict=True):
        by_group.setdefault(group, []).append(label * 2 + prediction)  # encode (y, yhat)

    # (group, support, selection_rate, tpr, fpr) — typed internally, rendered to JSON below.
    stats: list[tuple[str, int, float, float | None, float | None]] = []
    for group, encoded in sorted(by_group.items(), key=lambda item: -len(item[1])):
        support = len(encoded)
        actual_pos = sum(1 for code in encoded if code // 2 == 1)
        actual_neg = support - actual_pos
        tpr = sum(1 for code in encoded if code == 0b11) / actual_pos if actual_pos else None
        fpr = sum(1 for code in encoded if code == 0b01) / actual_neg if actual_neg else None
        selection_rate = sum(1 for code in encoded if code % 2 == 1) / support
        stats.append((group, support, round(selection_rate, 6), None if tpr is None else round(tpr, 6), None if fpr is None else round(fpr, 6)))

    qualifying = [row for row in stats if row[1] >= min_support]

    def max_ratio(values: list[float | None]) -> float | None:
        present = [value for value in values if value is not None]
        if len(present) < 2 or min(present) <= 0.0:
            return None
        return round(max(present) / min(present), 6)

    return {
        "column": column,
        "threshold": round(threshold, 6),
        "min_support": min_support,
        "groups": [
            {"group": group, "support": support, "selection_rate": selection_rate, "tpr": tpr, "fpr": fpr}
            for group, support, selection_rate, tpr, fpr in stats
        ],
        "disparity": {
            "qualifying_groups": [row[0] for row in qualifying],
            "tpr_ratio_max": max_ratio([row[3] for row in qualifying]),
            "selection_rate_ratio_max": max_ratio([row[2] for row in qualifying]),
        },
    }


def _top_coefficients(model, columns: list[str], top: int = 7) -> list[dict[str, object]]:
    """Signed standardized coefficients — a free explanation for a linear model."""
    try:
        coefficients = model.named_steps["logisticregression"].coef_[0]
    except (AttributeError, KeyError):
        return []
    ranked = sorted(zip(columns, coefficients, strict=True), key=lambda item: abs(item[1]), reverse=True)
    return [{"feature": name, "weight": round(float(weight), 6)} for name, weight in ranked[:top]]


def train(
    events_path: Path,
    artifact_dir: Path,
    fairness_column: str | None = "country",
    fairness_min_support: int = 20,
) -> dict[str, object]:
    rows = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    transactions = [Transaction.from_dict(row["transaction"] if "transaction" in row else row) for row in rows]
    ordered = sorted(zip(rows, transactions, strict=True), key=lambda item: item[1].event_time)
    processor = StatefulFeatureProcessor()
    feature_rows: list[dict[str, object]] = []
    labels: list[int] = []
    groups: list[str] = []

    def group_of(row: dict[str, object]) -> str:
        payload = row.get("transaction")
        if not isinstance(payload, dict):
            payload = row
        return str(payload.get(fairness_column, "")) if fairness_column else ""

    for row, transaction in ordered:
        features = processor.process(transaction)
        label_raw = row.get("label")
        if features is not None and isinstance(label_raw, int) and label_raw in (0, 1):
            feature_rows.append(features.to_dict())
            labels.append(label_raw)
            groups.append(group_of(row))
    if len(set(labels)) < 2:
        raise ValueError("training data must contain both fraud and non-fraud labels")

    frame = pd.DataFrame(feature_rows)
    split_index = max(1, int(len(frame) * 0.8))
    train_frame = frame.iloc[:split_index]
    train_labels = labels[:split_index]
    eval_frame = frame.iloc[split_index:]
    eval_labels = labels[split_index:]
    # Never evaluate on training data silently: if either split is degenerate,
    # fall back for fitting but mark the reported metrics as invalid instead of
    # publishing train-set ROC-AUC as if it were held-out performance.
    trained_on_full_data = False
    metrics_valid = True
    if len(set(train_labels)) < 2:
        train_frame = frame
        train_labels = labels
        trained_on_full_data = True
    if len(eval_frame) == 0 or len(set(eval_labels)) < 2:
        metrics_valid = False

    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, class_weight="balanced"))
    model.fit(train_frame[FEATURE_COLUMNS], train_labels)
    if metrics_valid:
        probabilities = model.predict_proba(eval_frame[FEATURE_COLUMNS])[:, 1]
        roc_auc, average_precision = _evaluate(eval_labels, probabilities)
        diagnostics = _threshold_diagnostics(eval_labels, probabilities)
        evaluation_basis = "held_out_time_ordered"
    else:
        probabilities = None
        roc_auc, average_precision = 0.0, 0.0
        diagnostics = None
        evaluation_basis = "insufficient_eval_split_metrics_invalid"

    metrics: dict[str, object] = {
        "model_version": "logistic-v1",
        "rows": float(len(frame)),
        "train_rows": float(len(train_frame)),
        "evaluation_rows": float(len(eval_frame)),
        "roc_auc": roc_auc,
        "average_precision": average_precision,
        "metrics_valid": metrics_valid,
        "trained_on_full_data_single_class_fallback": trained_on_full_data,
        "evaluation_basis": evaluation_basis,
        "split_strategy": "event_time_ordered_80_20",
    }
    if diagnostics is not None:
        metrics.update(diagnostics)
    metrics["top_coefficients"] = _top_coefficients(model, FEATURE_COLUMNS)
    if fairness_column and probabilities is not None:
        # ``groups`` is index-aligned with ``frame``; the held-out split is its tail.
        threshold_raw = diagnostics.get("best_f1_threshold") if diagnostics else None
        threshold = threshold_raw if isinstance(threshold_raw, float) else 0.5
        metrics["fairness"] = _fairness_report(
            groups[split_index:], eval_labels, probabilities, threshold, fairness_column, fairness_min_support
        )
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
    parser.add_argument(
        "--fairness-column",
        default="country",
        help="Categorical attribute of the raw rows for per-group metrics (empty string disables)",
    )
    parser.add_argument("--fairness-min-support", type=int, default=20)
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
    print(train(events_path, args.artifact_dir, args.fairness_column, args.fairness_min_support))


if __name__ == "__main__":
    main()
