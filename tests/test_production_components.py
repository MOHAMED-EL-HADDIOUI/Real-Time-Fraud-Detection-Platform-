from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from fraud_platform.api import app as app_module
from fraud_platform.config import Settings
from fraud_platform.api.app import app
from fraud_platform.decisions import DecisionStore, read_decisions
from fraud_platform.feature_store import FileFeatureStore
from fraud_platform.feedback import FeedbackStore
from fraud_platform.monitoring.cli import load_values, snapshot_features
from fraud_platform.monitoring.drift import drift_alert, missing_rate, population_stability_index
from fraud_platform.models import Features
from fraud_platform.scoring import ArtifactRiskScorer
from fraud_platform.sample_data import sample_transactions
from fraud_platform.streaming.processor import CheckpointedStreamProcessor


def test_api_health_and_score(tmp_path, monkeypatch) -> None:
    from fraud_platform.config import Settings
    from fraud_platform.api import app as app_module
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
            "event_time": datetime.now(timezone.utc).isoformat(),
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
    duplicate = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert duplicate.status_code == 409
    feedback = client.post("/v1/feedback", json={"transaction_id": "api-test-001", "label": 0, "observed_at": datetime.now(timezone.utc).isoformat()}, headers={"x-api-key": "test-secret"})
    assert feedback.status_code == 200
    assert "fraud_score_requests_total" in client.get("/metrics").text


def test_api_key_protection(tmp_path, monkeypatch) -> None:
    client = TestClient(app)
    monkeypatch.setattr(app_module, "settings", Settings(api_key="test-secret"))
    monkeypatch.setattr(app_module, "_feedback_store", FeedbackStore(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(app_module, "_decision_store", DecisionStore(tmp_path / "decisions.jsonl"))
    payload = {"transaction": {"transaction_id": "secure-001", "customer_id": "c", "event_time": datetime.now(timezone.utc).isoformat(), "amount": 10, "currency": "EUR", "country": "FR", "merchant_id": "m", "channel": "web"}}
    assert client.post("/v1/score", json=payload).status_code == 401
    assert client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"}).status_code == 200
    monkeypatch.setattr(app_module, "settings", Settings())


def test_feedback_endpoint_persists_label(tmp_path, monkeypatch) -> None:
    store = FeedbackStore(tmp_path / "feedback.jsonl")
    monkeypatch.setattr(app_module, "_feedback_store", store)
    monkeypatch.setattr(app_module, "settings", Settings(api_key="test-secret"))
    client = TestClient(app)
    observed = datetime.now(timezone.utc).isoformat()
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
    payload = {"transaction": {"transaction_id": "dec-001", "customer_id": "c", "event_time": datetime.now(timezone.utc).isoformat(), "amount": 10, "currency": "EUR", "country": "FR", "merchant_id": "m", "channel": "web"}}
    response = client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"})
    assert response.status_code == 200
    rows = read_decisions(tmp_path / "decisions.jsonl")
    assert len(rows) == 1
    assert rows[0]["transaction_id"] == "dec-001"
    assert rows[0]["model_version"] == response.json()["model_version"]
    assert "fraud_decisions_persisted_total" in client.get("/metrics").text
    # Duplicates are rejected and never persisted.
    assert client.post("/v1/score", json=payload, headers={"x-api-key": "test-secret"}).status_code == 409
    assert len(read_decisions(tmp_path / "decisions.jsonl")) == 1


def test_decision_store_tolerates_malformed_lines(tmp_path) -> None:
    path = tmp_path / "decisions.jsonl"
    path.write_text('{"transaction_id": "tx-1", "decision": "approve"}\nnot-json\n{"fraud_score": 0.5}\n', encoding="utf-8")
    rows = read_decisions(path)
    assert len(rows) == 1
    assert rows[0]["transaction_id"] == "tx-1"


def test_artifact_scorer_round_trip() -> None:
    scorer = ArtifactRiskScorer(Path("artifacts/model/model.joblib"))
    features = Features(transaction_id="model-test", customer_id="customer-model-test", event_time=datetime.now(timezone.utc), amount=50.0, customer_txn_count_5m=1, customer_amount_sum_5m=50.0, customer_distinct_countries_1h=1, merchant_txn_count_5m=1, is_new_country=0, is_high_amount=0)
    decision = scorer.score(features)
    assert decision.model_version == "logistic-v1"
    assert 0.0 <= decision.fraud_score <= 1.0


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
