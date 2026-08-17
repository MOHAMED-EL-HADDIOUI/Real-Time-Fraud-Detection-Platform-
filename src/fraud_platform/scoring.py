from __future__ import annotations

from pathlib import Path
from time import perf_counter

from .feature_columns import FEATURE_COLUMNS
from .models import Decision, Features


class BaselineRiskScorer:
    def __init__(self, model_version: str = "baseline-v1", review_threshold: float = 0.35, decline_threshold: float = 0.70) -> None:
        self.model_version = model_version
        self.review_threshold = review_threshold
        self.decline_threshold = decline_threshold

    def _score_value(self, features: Features) -> float:
        return (
            0.08 * min(features.customer_txn_count_5m, 10)
            + 0.002 * min(features.customer_amount_sum_5m, 1000)
            + 0.18 * min(features.customer_distinct_countries_1h, 3)
            + 0.08 * min(features.merchant_txn_count_5m, 8)
            + 0.28 * features.is_new_country
            + 0.25 * features.is_high_amount
        )

    def score(self, features: Features) -> Decision:
        started = perf_counter()
        fraud_score = round(min(self._score_value(features), 0.99), 6)
        return self._decision(features, fraud_score, round((perf_counter() - started) * 1000, 4))

    def _decision(self, features: Features, fraud_score: float, latency_ms: float) -> Decision:
        if fraud_score >= self.decline_threshold:
            decision = "decline"
        elif fraud_score >= self.review_threshold:
            decision = "review"
        else:
            decision = "approve"
        return Decision(
            transaction_id=features.transaction_id,
            event_time=features.event_time,
            fraud_score=fraud_score,
            decision=decision,
            model_version=self.model_version,
            latency_ms=latency_ms,
        )


class ArtifactRiskScorer(BaselineRiskScorer):
    def __init__(self, artifact_path: Path, model_version: str = "logistic-v1", **kwargs) -> None:
        super().__init__(model_version=model_version, **kwargs)
        import joblib
        import pandas as pd

        self._model = joblib.load(artifact_path)
        self._dataframe = pd.DataFrame

    def score(self, features: Features) -> Decision:
        started = perf_counter()
        row = self._dataframe([[getattr(features, column) for column in FEATURE_COLUMNS]], columns=FEATURE_COLUMNS)
        fraud_score = round(float(self._model.predict_proba(row)[0][1]), 6)
        return self._decision(features, fraud_score, round((perf_counter() - started) * 1000, 4))
