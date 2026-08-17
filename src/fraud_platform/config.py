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


settings = Settings()
