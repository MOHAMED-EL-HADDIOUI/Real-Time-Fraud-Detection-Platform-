from __future__ import annotations

import json
from pathlib import Path

from fraud_platform.batch.train import train
from fraud_platform.synthetic import generate_synthetic_events, write_events


def test_synthetic_events_are_deterministic_for_a_seed() -> None:
    first = generate_synthetic_events(n_customers=6, events_per_customer=8, seed=11)
    second = generate_synthetic_events(n_customers=6, events_per_customer=8, seed=11)
    assert first == second
    ids = [row["transaction"]["transaction_id"] for row in first]
    assert len(ids) == len(set(ids))


def test_synthetic_rows_carry_transaction_and_label() -> None:
    rows = generate_synthetic_events(n_customers=10, events_per_customer=10, seed=3)
    assert all(set(row) == {"transaction", "label"} for row in rows)
    assert all(row["label"] in (0, 1) for row in rows)
    assert {row["transaction"]["customer_id"] for row in rows} == {f"cust-{i:03d}" for i in range(1, 11)}
    timestamps = [row["transaction"]["event_time"] for row in rows]
    assert timestamps == sorted(timestamps)
    fraud = sum(row["label"] for row in rows)
    assert 0 < fraud < len(rows)


def test_write_events_produces_jsonl(tmp_path: Path) -> None:
    rows = generate_synthetic_events(n_customers=4, events_per_customer=5, seed=5)
    output = tmp_path / "out" / "synthetic.jsonl"
    write_events(rows, output)
    lines = output.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(rows)
    assert [json.loads(line) for line in lines] == rows


def test_training_on_synthetic_data_is_not_degenerate(tmp_path: Path) -> None:
    # The generator must yield a problem real signal can learn from: with the
    # time-ordered split, the evaluation set must contain both classes and the
    # model must separate them well without being trivially perfect (the 4-row
    # fixture reports ROC-AUC 1.0 because there is nothing to learn).
    rows = generate_synthetic_events(seed=7)
    events_path = tmp_path / "synthetic_labeled.jsonl"
    write_events(rows, events_path)
    metrics = train(events_path, tmp_path / "model")
    assert metrics["rows"] >= 1000
    assert metrics["evaluation_rows"] > 20
    assert metrics["roc_auc"] >= 0.90
    assert metrics["roc_auc"] < 1.0
    assert metrics["average_precision"] >= 0.80
    assert metrics["metrics_valid"] is True
    # Fairness report: per-country error/selection rates on the held-out split.
    fairness = metrics["fairness"]
    assert fairness["column"] == "country"
    assert len(fairness["groups"]) > 1
    disparity = fairness["disparity"]
    assert disparity["tpr_ratio_max"] is None or disparity["tpr_ratio_max"] >= 1
    assert (tmp_path / "model" / "model.joblib").exists()
    assert (tmp_path / "model" / "manifest.json").exists()
