from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Literal

DecisionKind = Literal["approve", "review", "decline"]


@dataclass(frozen=True)
class Transaction:
    transaction_id: str
    customer_id: str
    event_time: datetime
    amount: float
    currency: str
    country: str
    merchant_id: str
    channel: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Transaction:
        try:
            event_time = datetime.fromisoformat(str(payload["event_time"]).replace("Z", "+00:00"))
        except (ValueError, KeyError) as e:
            raise ValueError(f"Invalid event_time in payload: {e}") from e
        return cls(
            transaction_id=str(payload["transaction_id"]),
            customer_id=str(payload["customer_id"]),
            event_time=event_time,
            amount=float(payload["amount"]),
            currency=str(payload["currency"]),
            country=str(payload["country"]),
            merchant_id=str(payload["merchant_id"]),
            channel=str(payload["channel"]),
        )

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["event_time"] = self.event_time.isoformat()
        return result


@dataclass(frozen=True)
class Features:
    transaction_id: str
    customer_id: str
    event_time: datetime
    amount: float
    customer_txn_count_5m: int
    customer_amount_sum_5m: float
    customer_distinct_countries_1h: int
    merchant_txn_count_5m: int
    is_new_country: int
    is_high_amount: int

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["event_time"] = self.event_time.isoformat()
        return result


@dataclass(frozen=True)
class Decision:
    transaction_id: str
    event_time: datetime
    fraud_score: float
    decision: DecisionKind
    model_version: str
    latency_ms: float

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["event_time"] = self.event_time.isoformat()
        return result
