from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_FUTURE_SKEW = timedelta(minutes=5)


class TransactionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0"] = "1.0"
    transaction_id: str = Field(min_length=1, max_length=128)
    customer_id: str = Field(min_length=1, max_length=128)
    event_time: datetime
    amount: float = Field(gt=0, le=1_000_000)
    currency: str = Field(min_length=3, max_length=3)
    country: str = Field(min_length=2, max_length=2)
    merchant_id: str = Field(min_length=1, max_length=128)
    channel: Literal["web", "mobile", "pos", "api"]

    @field_validator("currency", "country")
    @classmethod
    def uppercase_code(cls, value: str) -> str:
        return value.upper()

    @field_validator("event_time")
    @classmethod
    def bounded_future_skew(cls, value: datetime) -> datetime:
        # A single far-future timestamp would evict every sliding window in the
        # shared feature processor, so requests may only be modestly ahead of
        # server time. Naive timestamps are interpreted as UTC.
        event_time = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        if event_time > datetime.now(UTC) + MAX_FUTURE_SKEW:
            raise ValueError("event_time is more than 5 minutes in the future")
        return value


class ScoreRequest(BaseModel):
    transaction: TransactionEvent


class ScoreResponse(BaseModel):
    transaction_id: str
    fraud_score: float
    decision: Literal["approve", "review", "decline"]
    model_version: str
    latency_ms: float
    duplicate: bool = False


class FeedbackEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_id: str
    label: Literal[0, 1]
    observed_at: datetime
