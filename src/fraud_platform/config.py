from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    model_version: str = os.getenv("FRAUD_MODEL_VERSION", "baseline-v1")
    log_level: str = os.getenv("FRAUD_LOG_LEVEL", "INFO")
    environment: str = os.getenv("FRAUD_ENVIRONMENT", "dev")
    api_key: str = os.getenv("FRAUD_API_KEY", "")
    model_path: str | None = os.getenv("FRAUD_MODEL_PATH") or None
    feedback_path: str = os.getenv("FRAUD_FEEDBACK_PATH", "artifacts/feedback.jsonl")
    decisions_path: str = os.getenv("FRAUD_DECISIONS_PATH", "artifacts/decisions_online.jsonl")
    cors_origins: str = os.getenv(
        "FRAUD_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    rate_limit_per_min: int = int(os.getenv("FRAUD_RATE_LIMIT_PER_MIN", "300"))
    # Per-write fsync for the decision/feedback stores. Disabling trades
    # crash durability for write throughput on busy endpoints.
    fsync_writes: bool = os.getenv("FRAUD_FSYNC", "1").lower() not in ("0", "false", "no")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
