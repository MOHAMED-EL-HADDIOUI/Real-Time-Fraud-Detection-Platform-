from datetime import datetime, timedelta, timezone

from fraud_platform.features import StatefulFeatureProcessor
from fraud_platform.models import Transaction
from fraud_platform.sample_data import sample_transactions
from fraud_platform.scoring import BaselineRiskScorer


def test_duplicate_transaction_is_ignored() -> None:
    processor = StatefulFeatureProcessor()
    transaction = sample_transactions()[0]
    assert processor.process(transaction) is not None
    assert processor.process(transaction) is None


def test_features_are_point_in_time_correct() -> None:
    processor = StatefulFeatureProcessor()
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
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


def test_high_risk_transaction_is_declined() -> None:
    processor = StatefulFeatureProcessor()
    transaction = sample_transactions()[3]
    features = processor.process(transaction)
    assert features is not None
    decision = BaselineRiskScorer().score(features)
    assert decision.decision in {"review", "decline"}
    assert decision.fraud_score > 0
