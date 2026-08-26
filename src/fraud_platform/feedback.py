"""Persistent storage for /v1/feedback labels.

Labels are appended as JSONL rows; the latest write wins when a transaction is
re-labeled. The format is deliberately consumable by the replay step (merged
into ``artifacts/labeled.jsonl``) and batch training (``train --replay-dir``),
so operational feedback flows back into model retraining.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Lock


class FeedbackStore:
    """JSONL feedback store with locked append-only writes.

    Appends are O(1); the latest write wins per ``transaction_id`` because
    ``read_labels`` scans in order and overwrites earlier labels. Readers
    already tolerate blank or torn lines, so a crash mid-write cannot corrupt
    previously committed labels.
    """

    def __init__(self, path: Path, fsync: bool = True) -> None:
        self.path = path
        self.fsync = fsync
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()

    def record(self, transaction_id: str, label: int, observed_at: str) -> None:
        row = json.dumps(
            {"transaction_id": transaction_id, "label": label, "observed_at": observed_at},
            separators=(",", ":"),
        )
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(row + "\n")
                handle.flush()
                if self.fsync:
                    os.fsync(handle.fileno())

    def labels(self) -> dict[str, int]:
        return read_labels(self.path)


def read_labels(path: Path) -> dict[str, int]:
    """Latest label per transaction_id; tolerates blank or malformed lines."""
    if not path.exists():
        return {}
    labels: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            labels[str(row["transaction_id"])] = int(row["label"])
        except (KeyError, TypeError, ValueError):
            continue
    return labels
