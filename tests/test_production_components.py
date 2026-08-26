from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fraud_platform.api import app as app_module
from fraud_platform.api.app import app
from fraud_platform.batch.train import train
from fraud_platform.config import Settings
from fraud_platform.decisions import DecisionStore, read_decisions
from fraud_platform.feature_store import FileFeatureStore
from fraud_platform.feedback import FeedbackStore
from fraud_platform.models import Features
from fraud_platform.monitoring.cli import load_strings, load_values, snapshot_features
from fraud_platform.monitoring.drift import (
    categorical_distance,
    drift_alert,
    missing_rate,
    population_stability_index,
)
from fraud_platform.sample_data import sample_transactions
from fraud_platform.scoring import ArtifactRiskScorer
from fraud_platform.streaming.processor import CheckpointedStreamProcessor
from fraud_platform.synthetic import generate_synthetic_events, write_events


def _train_hermetic_model(tmp_path: Path) -> Path:
    """Train a real model inside tmp_path so no gitignored artifact is needed."""
    events_path = tmp_path / "synthetic_labeled.jsonl"
    write_events(generate_synthetic_events(seed=7), events_path)
    train(events_path, tmp_path / "model")
    return tmp_path / "model" / "model.joblib"


def test_api_health_and_score(tmp_path, monkeypatch) -> None:
    from fraud_platform.api import app as app_module
    from fraud_platform.config import Settings
    # API key required by new enforcement
    app_module.settings = Settings(api_key="test-secret")
    monkeypatch.setattr(app_module, "_feedback_store", FeedbackStore(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(app_module, "_decision_store", DecisionStore(tmp_path / "decisions.jsonl"))
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    payload = {
        "transaction": {
            "transaction_id": "api-test-001",
            "customer_id": "api-customer",
            "event_time": datetime.now(UTC).isoformat(),
            "amount": 25.0,
            "currency": "eur",
            "country": "fr",
            "merchant_id": "api-merchant",
            "channel": "web",
        }
    }
    response = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert response.status_code == 200
    assert response.json()["decision"] in {"approve", "review", "decline"}
    # Idempotent replay: a duplicate returns the original decision, not an error.
    duplicate = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert duplicate.status_code == 200
    duplicate_body = duplicate.json()
    assert duplicate_body["duplicate"] is True
    assert duplicate_body["fraud_score"] == response.json()["fraud_score"]
    assert duplicate_body["model_version"] == response.json()["model_version"]
    feedback = client.post("/v1/feedback", json={"transaction_id": "api-test-001", "label": 0, "observed_at": datetime.now(UTC).isoformat()}, headers={"x-api-key": "test-secret"})
    assert feedback.status_code == 200
    assert "fraud_score_requests_total" in client.get("/metrics").text
    assert "fraud_score_latency_ms_count" in client.get("/metrics").text


def test_far_future_event_time_is_rejected(monkeypatch) -> None:
    app_module.settings = Settings(api_key="test-secret")
    client = TestClient(app)
    payload = {
        "transaction": {
            "transaction_id": "skew-001",
            "customer_id": "c",
            "event_time": (datetime.now(UTC) + timedelta(days=365)).isoformat(),
            "amount": 10,
            "currency": "EUR",
            "country": "FR",
            "merchant_id": "m",
            "channel": "web",
        }
    }
    response = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert response.status_code == 422
    body = response.json()
    # Validation failures use the same envelope as every other error.
    assert body["status_code"] == 422
    assert "event_time" in body["message"]


def test_api_key_protection(tmp_path, monkeypatch) -> None:
    client = TestClient(app)
    monkeypatch.setattr(app_module, "settings", Settings(api_key="test-secret"))
    monkeypatch.setattr(app_module, "_feedback_store", FeedbackStore(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(app_module, "_decision_store", DecisionStore(tmp_path / "decisions.jsonl"))
    payload = {"transaction": {"transaction_id": "secure-001", "customer_id": "c", "event_time": datetime.now(UTC).isoformat(), "amount": 10, "currency": "EUR", "country": "FR", "merchant_id": "m", "channel": "web"}}
    assert client.post("/v1/score", json=payload).status_code == 401
    assert client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"}).status_code == 200
    monkeypatch.setattr(app_module, "settings", Settings())


def test_feedback_for_unknown_transaction_is_rejected(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(app_module, "settings", Settings(api_key="test-secret"))
    decision_store = DecisionStore(tmp_path / "decisions.jsonl")
    monkeypatch.setattr(app_module, "_decision_store", decision_store)
    monkeypatch.setattr(app_module, "_feedback_store", FeedbackStore(tmp_path / "feedback.jsonl"))
    client = TestClient(app)
    observed = datetime.now(UTC).isoformat()
    # The API never scored this transaction: the label cannot be attributed.
    response = client.post(
        "/v1/feedback",
        json={"transaction_id": "never-scored", "label": 1, "observed_at": observed},
        headers={"x-api-key": "test-secret"},
    )
    assert response.status_code == 404
    assert decision_store.decisions() == []


def test_feedback_endpoint_persists_label(tmp_path, monkeypatch) -> None:
    store = FeedbackStore(tmp_path / "feedback.jsonl")
    monkeypatch.setattr(app_module, "_feedback_store", store)
    decision_store = DecisionStore(tmp_path / "decisions.jsonl")
    monkeypatch.setattr(app_module, "_decision_store", decision_store)
    monkeypatch.setattr(app_module, "settings", Settings(api_key="test-secret"))
    client = TestClient(app)
    observed = datetime.now(UTC).isoformat()
    # The API must have recorded a decision before a label can annotate it.
    scored = client.post(
        "/v1/score",
        json={"transaction": {"transaction_id": "fb-001", "customer_id": "c", "event_time": observed, "amount": 10, "currency": "EUR", "country": "FR", "merchant_id": "m", "channel": "web"}},
        headers={"x-api-key": "test-secret"},
    )
    assert scored.status_code == 200
    response = client.post(
        "/v1/feedback",
        json={"transaction_id": "fb-001", "label": 1, "observed_at": observed},
        headers={"x-api-key": "test-secret"},
    )
    assert response.status_code == 200
    assert store.labels() == {"fb-001": 1}
    # Re-labeling the same transaction: the latest label wins.
    client.post(
        "/v1/feedback",
        json={"transaction_id": "fb-001", "label": 0, "observed_at": observed},
        headers={"x-api-key": "test-secret"},
    )
    assert store.labels() == {"fb-001": 0}
    # Persistence survives a fresh store instance on the same file.
    assert FeedbackStore(tmp_path / "feedback.jsonl").labels() == {"fb-001": 0}
    assert "fraud_feedback_events_total" in client.get("/metrics").text


def test_score_endpoint_persists_decision(tmp_path, monkeypatch) -> None:
    store = DecisionStore(tmp_path / "decisions.jsonl")
    monkeypatch.setattr(app_module, "_decision_store", store)
    monkeypatch.setattr(app_module, "_feedback_store", FeedbackStore(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(app_module, "settings", Settings(api_key="test-secret"))
    client = TestClient(app)
    payload = {"transaction": {"transaction_id": "dec-001", "customer_id": "c", "event_time": datetime.now(UTC).isoformat(), "amount": 10, "currency": "EUR", "country": "FR", "merchant_id": "m", "channel": "web"}}
    response = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert response.status_code == 200
    rows = read_decisions(tmp_path / "decisions.jsonl")
    assert len(rows) == 1
    assert rows[0]["transaction_id"] == "dec-001"
    assert rows[0]["model_version"] == response.json()["model_version"]
    assert "fraud_decisions_persisted_total" in client.get("/metrics").text
    # Duplicates are never persisted twice; the original decision is replayed.
    replay = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert len(read_decisions(tmp_path / "decisions.jsonl")) == 1


def test_decision_store_tolerates_malformed_lines(tmp_path) -> None:
    path = tmp_path / "decisions.jsonl"
    path.write_text('{"transaction_id": "tx-1", "decision": "approve"}\nnot-json\n{"fraud_score": 0.5}\n', encoding="utf-8")
    rows = read_decisions(path)
    assert len(rows) == 1
    assert rows[0]["transaction_id"] == "tx-1"


def test_stores_support_fsync_disabled(tmp_path) -> None:
    from datetime import datetime

    from fraud_platform.models import Decision

    decision_store = DecisionStore(tmp_path / "decisions.jsonl", fsync=False)
    feedback_store = FeedbackStore(tmp_path / "feedback.jsonl", fsync=False)
    decision_store.record(Decision("tx-f", datetime.now(UTC), 0.5, "approve", "baseline-v1", 0.1))
    feedback_store.record("tx-f", 1, datetime.now(UTC).isoformat())
    assert [row["transaction_id"] for row in decision_store.decisions()] == ["tx-f"]
    assert feedback_store.labels() == {"tx-f": 1}


def test_artifact_scorer_round_trip(tmp_path: Path) -> None:
    scorer = ArtifactRiskScorer(_train_hermetic_model(tmp_path))
    features = Features(transaction_id="model-test", customer_id="customer-model-test", event_time=datetime.now(UTC), amount=50.0, customer_txn_count_5m=1, customer_amount_sum_5m=50.0, customer_distinct_countries_1h=1, merchant_txn_count_5m=1, is_new_country=0, is_high_amount=0)
    decision = scorer.score(features)
    assert decision.model_version == "logistic-v1"
    assert 0.0 <= decision.fraud_score <= 1.0


def test_artifact_scorer_refuses_tampered_model(tmp_path: Path) -> None:
    model_path = _train_hermetic_model(tmp_path)
    model_path.write_bytes(model_path.read_bytes() + b"tampered")
    with pytest.raises(RuntimeError, match="sha256 mismatch"):
        ArtifactRiskScorer(model_path)


def test_rate_limiter_blocks_flood(monkeypatch) -> None:
    from fraud_platform.api.app import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(limit=3)
    assert [limiter.allow("client-a") for _ in range(3)] == [True, True, True]
    assert limiter.allow("client-a") is False
    assert limiter.allow("client-b") is True


def test_feature_store_round_trip(tmp_path) -> None:
    store = FileFeatureStore(tmp_path / "features.json")
    store.put("customer-1", {"count": 3})
    assert store.get("customer-1") == {"count": 3}
    assert FileFeatureStore(tmp_path / "features.json").get("customer-1") == {"count": 3}


def test_stream_checkpoint_skips_replayed_sequences(tmp_path) -> None:
    processor = CheckpointedStreamProcessor(tmp_path / "checkpoint")
    transactions = sample_transactions()[:2]
    assert len(processor.process_records([(0, transactions[0]), (1, transactions[1])])) == 2
    assert processor.process_records([(0, transactions[0]), (1, transactions[1])]) == []


def test_drift_and_quality_alerts() -> None:
    psi = population_stability_index([1, 1, 1, 1], [2, 2, 2, 2])
    assert drift_alert(psi)["status"] in {"ok", "alert"}
    assert missing_rate([{"a": 1}, {"a": None}], ["a"])["a"] == 0.5


def test_categorical_distance_flags_decision_mix_shift() -> None:
    identical = categorical_distance(["approve", "approve", "decline"], ["decline", "approve", "approve"])
    assert identical == 0.0
    disjoint = categorical_distance(["approve", "approve"], ["decline", "decline"])
    assert disjoint == 1.0
    assert drift_alert(disjoint, 0.20)["status"] == "alert"


def test_load_strings_reads_decision_field(tmp_path) -> None:
    path = tmp_path / "decisions.jsonl"
    path.write_text('{"decision": "approve"}\n{"decision": "decline"}\nnot-json\n', encoding="utf-8")
    assert load_strings(path, "decision") == ["approve", "decline"]


def test_monitor_snapshot_creates_reference_baseline(tmp_path) -> None:
    source = tmp_path / "features.jsonl"
    source.write_text('{"amount": 10}\n{"amount": 20}\n', encoding="utf-8")
    snapshot_features(tmp_path / "features_reference.jsonl", source)
    reference_values = load_values(tmp_path / "features_reference.jsonl", "amount")
    # Same data: PSI is exactly 0 against the freshly snapshotted baseline.
    assert population_stability_index(reference_values, load_values(source, "amount")) == 0.0
    shifted = tmp_path / "shifted.jsonl"
    shifted.write_text('{"amount": 900}\n{"amount": 1200}\n', encoding="utf-8")
    psi = population_stability_index(reference_values, load_values(shifted, "amount"))
    assert drift_alert(psi)["status"] == "alert"
