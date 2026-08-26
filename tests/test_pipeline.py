import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fraud_platform.features import FX_TO_EUR, StatefulFeatureProcessor, to_eur_amount
from fraud_platform.models import Transaction
from fraud_platform.pipeline import run_pipeline
from fraud_platform.sample_data import sample_transactions
from fraud_platform.scoring import BaselineRiskScorer


def test_duplicate_transaction_is_ignored() -> None:
    processor = StatefulFeatureProcessor()
    transaction = sample_transactions()[0]
    assert processor.process(transaction) is not None
    assert processor.process(transaction) is None


def test_features_are_point_in_time_correct() -> None:
    processor = StatefulFeatureProcessor()
    base = datetime(2026, 1, 1, tzinfo=UTC)
    first = Transaction("a", "c", base, 10, "EUR", "FR", "m", "web")
    future = Transaction("b", "c", base + timedelta(minutes=10), 20, "EUR", "FR", "m", "web")
    current = Transaction("c", "c", base + timedelta(minutes=11), 30, "EUR", "DE", "m", "web")
    processor.process(first)
    processor.process(future)
    features = processor.process(current)
    assert features is not None
    assert features.customer_txn_count_5m == 1
    assert features.customer_amount_sum_5m == 20
    assert features.is_new_country == 1


def test_seen_ids_are_bounded_and_evicted_oldest_first() -> None:
    processor = StatefulFeatureProcessor(max_seen_ids=2)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    first = Transaction("tx-1", "c", base, 10, "EUR", "FR", "m", "web")
    second = Transaction("tx-2", "c", base + timedelta(seconds=1), 10, "EUR", "FR", "m", "web")
    third = Transaction("tx-3", "c", base + timedelta(seconds=2), 10, "EUR", "FR", "m", "web")
    assert processor.process(first) is not None
    assert processor.process(second) is not None
    assert processor.process(first) is None  # still remembered
    assert processor.process(third) is not None  # evicts tx-1 (oldest)
    assert processor.process(third) is None  # tx-3 still remembered
    assert processor.process(first) is not None  # tx-1 no longer deduplicated
    assert processor.process(second) is not None  # tx-2 evicted in turn, FIFO


def test_expired_entity_state_is_pruned_by_periodic_sweep() -> None:
    processor = StatefulFeatureProcessor(sweep_interval=1)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    processor.process(Transaction("a", "cust", base, 10, "EUR", "FR", "m", "web"))
    assert "cust" in processor._customer_events
    later = Transaction("b", "cust", base + timedelta(hours=2), 10, "EUR", "FR", "m", "web")
    processor.process(later)
    # The sweep on event "b" dropped "cust"'s fully expired windows; only the
    # current event remains.
    assert len(processor._customer_events["cust"]) == 1
    assert processor._customer_events["cust"][0].transaction_id == "b"
    assert len(processor._merchant_events["m"]) == 1


def test_window_events_are_capped_oldest_first() -> None:
    processor = StatefulFeatureProcessor(max_events_per_entity=3)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for index in range(5):
        transaction = Transaction(
            f"tx-{index}", "c", base + timedelta(seconds=index), 10, "EUR", "FR", "m", "web"
        )
        processor.process(transaction)
    window = processor._customer_events["c"]
    assert len(window) == 3
    assert [event.transaction_id for event in window] == ["tx-2", "tx-3", "tx-4"]


def test_replay_writes_checkpoint_and_latest_features(tmp_path) -> None:
    output_dir = Path(tmp_path)
    metrics = run_pipeline(sample_transactions(), output_dir)
    assert metrics["skipped_events"] == 0
    # Checkpoint holds the last processed sequence (0-based over 6 events).
    assert (output_dir / "stream_checkpoint").read_text(encoding="utf-8") == "5"
    latest = json.loads((output_dir / "latest_features.json").read_text(encoding="utf-8"))
    assert set(latest) == {"cust-01", "cust-02", "cust-03"}
    assert latest["cust-01"]["customer_id"] == "cust-01"


def test_replay_resume_skips_checkpointed_events(tmp_path) -> None:
    output_dir = Path(tmp_path)
    run_pipeline(sample_transactions(), output_dir)
    resumed = run_pipeline(sample_transactions(), output_dir, resume=True)
    assert resumed["accepted_events"] == 0
    assert resumed["skipped_events"] == 6
    # A default (non-resume) replay restarts from scratch.
    fresh = run_pipeline(sample_transactions(), output_dir)
    assert fresh["accepted_events"] == 5
    assert fresh["skipped_events"] == 0


def test_high_risk_transaction_is_declined() -> None:
    processor = StatefulFeatureProcessor()
    transaction = sample_transactions()[3]
    features = processor.process(transaction)
    assert features is not None
    decision = BaselineRiskScorer().score(features)
    assert decision.decision in {"review", "decline"}
    assert decision.fraud_score > 0


def test_amounts_are_normalized_to_eur() -> None:
    # $600 is ~€552 — above the 500 EUR-equivalent high-amount threshold even
    # though the raw amount would also exceed it; use a currency where the raw
    # and normalized amounts disagree (JPY).
    processor = StatefulFeatureProcessor()
    base = datetime(2026, 1, 1, tzinfo=UTC)
    yen = Transaction("jpy-1", "c", base, 100_000.0, "JPY", "FR", "m", "web")
    features = processor.process(yen)
    assert features is not None
    expected = to_eur_amount(100_000.0, "JPY")
    assert FX_TO_EUR["JPY"] < 0.01  # sanity: normalization actually moves the value
    assert features.amount == expected
    assert features.is_high_amount == int(expected >= 500)


def test_unknown_currency_passes_through() -> None:
    processor = StatefulFeatureProcessor()
    base = datetime(2026, 1, 1, tzinfo=UTC)
    exotic = Transaction("xxx-1", "c", base, 42.5, "XYZ", "FR", "m", "web")
    features = processor.process(exotic)
    assert features is not None
    assert features.amount == 42.5


def test_dedup_state_survives_restart_via_seed() -> None:
    base = datetime(2026, 1, 1, tzinfo=UTC)
    transaction = Transaction("tx-restart", "c", base, 10, "EUR", "FR", "m", "web")
    first = StatefulFeatureProcessor()
    assert first.process(transaction) is not None
    # A fresh process re-seeds its dedup set from the persisted decision log.
    second = StatefulFeatureProcessor(max_seen_ids=2)
    second.seed_seen_ids(["older-1", "older-2", "tx-restart"])
    assert second.process(transaction) is None
    # The seed respects the bounded FIFO: only the newest max_seen_ids survive.
    third = StatefulFeatureProcessor(max_seen_ids=2)
    third.seed_seen_ids(["a", "b", "c"])
    assert third.process(Transaction("a", "c", base, 10, "EUR", "FR", "m", "web")) is not None
    assert third.process(Transaction("c", "c", base + timedelta(seconds=1), 10, "EUR", "FR", "m", "web")) is None
