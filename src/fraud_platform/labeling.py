"""Seed labels for the demo feedback loop.

``data/feedback_labels.jsonl`` mimics labels an analyst would send to
``POST /v1/feedback`` (same row shape) for the transactions replayed by
``fraud_platform.cli``. ``make label-demo`` imports it into the configured
feedback store (``FRAUD_FEEDBACK_PATH``, default ``artifacts/feedback.jsonl``);
``make replay`` then merges the labels into ``artifacts/labeled.jsonl`` and
``fraud-train --replay-dir artifacts`` picks them up. The result is a working
label -> retrain -> reload cycle without a cloud account.

The labels encode a plausible fraud pattern: tx-003 and tx-004 are a burst of
high amounts in new countries for the same customer, the rest is legitimate.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .feedback import FeedbackStore

SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "feedback_labels.jsonl"


def _read(path: Path) -> list[tuple[str, int, str]]:
    rows: list[tuple[str, int, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        observed_at = str(row.get("observed_at") or datetime.now(timezone.utc).isoformat())
        rows.append((str(row["transaction_id"]), int(row["label"]), observed_at))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Import demo labels into the feedback store")
    parser.add_argument("--file", type=Path, default=SEED_PATH, help="Seed file with /v1/feedback-shaped rows")
    parser.add_argument("--output", type=Path, default=None, help="Feedback store path (default: FRAUD_FEEDBACK_PATH)")
    args = parser.parse_args()

    store = FeedbackStore(args.output or Path(settings.feedback_path))
    rows = _read(args.file)
    for transaction_id, label, observed_at in rows:
        store.record(transaction_id, label, observed_at)
    print(f"imported {len(rows)} labels into {store.path}")


if __name__ == "__main__":
    main()
