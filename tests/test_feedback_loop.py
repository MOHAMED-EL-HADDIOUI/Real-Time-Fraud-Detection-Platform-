from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fraud_platform.feedback import FeedbackStore, read_labels
from fraud_platform.models import Transaction
from fraud_platform.pipeline import run_pipeline
from fraud_platform.sample_data import sample_transactions


def test_feedback_store_round_trip(tmp_path: Path) -> None:
    store = FeedbackStore(tmp_path / "feedback.jsonl")
    store.record("tx-1", 1, "2026-01-16T09:00:00+00:00")
    store.record("tx-2", 0, "2026-01-16T09:01:00+00:00")
    assert read_labels(tmp_path / "feedback.jsonl") == {"tx-1": 1, "tx-2": 0}
    # A fresh store instance sees the persisted rows.
    assert FeedbackStore(tmp_path / "feedback.jsonl").labels() == {"tx-1": 1, "tx-2": 0}


def test_feedback_store_last_write_wins(tmp_path: Path) -> None:
    store = FeedbackStore(tmp_path / "feedback.jsonl")
    store.record("tx-1", 0, "2026-01-16T09:00:00+00:00")
    store.record("tx-1", 1, "2026-01-16T09:30:00+00:00")
    assert store.labels() == {"tx-1": 1}


def test_feedback_store_skips_malformed_lines(tmp_path: Path) -> None:
    path = tmp_path / "feedback.jsonl"
    path.write_text('{"transaction_id": "tx-1", "label": 1}\nnot-json\n{"label": 7}\n', encoding="utf-8")
    assert read_labels(path) == {"tx-1": 1}


def test_replay_writes_labeled_jsonl(tmp_path: Path) -> None:
    metrics = run_pipeline(sample_transactions(), tmp_path, labels={"tx-001": 0, "tx-003": 1, "tx-unknown": 1})
    assert metrics["labeled_events"] == 2
    rows = [json.loads(line) for line in (tmp_path / "labeled.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {row["transaction"]["transaction_id"] for row in rows} == {"tx-001", "tx-003"}
    # Rows carry raw transactions (not feature vectors) so batch training can
    # re-derive features itself.
    assert all({"currency", "merchant_id", "channel"} <= set(row["transaction"]) for row in rows)


def test_replay_without_labels_writes_empty_labeled_jsonl(tmp_path: Path) -> None:
    metrics = run_pipeline(sample_transactions(), tmp_path)
    assert metrics["labeled_events"] == 0
    assert (tmp_path / "labeled.jsonl").read_text(encoding="utf-8") == ""


def _feedback_transaction(event_id: str, minute_offset: int, amount: float) -> dict[str, object]:
    transaction = Transaction(
        event_id,
        "cust-9",
        datetime(2026, 2, 1, 12, 0, tzinfo=timezone.utc) + timedelta(minutes=minute_offset),
        amount,
        "EUR",
        "FR",
        "m-9",
        "web",
    )
    return transaction.to_dict()


def test_training_on_feedback_labeled_events(tmp_path: Path) -> None:
    from fraud_platform.batch.train import train, write_merged_training_events

    rows = [
        {"transaction": _feedback_transaction("fb-a", 0, 20.0), "label": 0},
        {"transaction": _feedback_transaction("fb-b", 1, 30.0), "label": 0},
        {"transaction": _feedback_transaction("fb-c", 2, 900.0), "label": 1},
        {"transaction": _feedback_transaction("fb-d", 3, 950.0), "label": 1},
    ]
    merged_path = write_merged_training_events([json.dumps(row) for row in rows], tmp_path)
    metrics = train(merged_path, tmp_path / "model")
    assert metrics["rows"] == 4
    assert (tmp_path / "model" / "model.joblib").exists()
    assert (tmp_path / "model" / "manifest.json").exists()
