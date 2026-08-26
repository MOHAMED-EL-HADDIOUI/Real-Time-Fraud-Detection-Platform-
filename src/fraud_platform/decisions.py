"""Persistent storage for online scoring decisions made by the API.

Every accepted ``/v1/score`` decision is appended as a JSONL row, so live
decisions survive process restarts for audit and can be joined with feedback
labels later. The batch path archives its own per-replay ``decisions.jsonl``;
the online path writes ``decisions_online.jsonl`` so the two never overwrite
each other.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Lock

from .models import Decision


class DecisionStore:
    """JSONL decision store with locked append-only writes.

    Same durability contract as ``FeedbackStore``: appends are O(1), each write
    is flushed and fsynced, and readers tolerate blank or torn lines, so a
    crash mid-write cannot corrupt previously committed decisions.
    """

    def __init__(self, path: Path, fsync: bool = True) -> None:
        self.path = path
        self.fsync = fsync
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()

    def record(self, decision: Decision) -> None:
        row = json.dumps(decision.to_dict(), separators=(",", ":"))
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(row + "\n")
                handle.flush()
                if self.fsync:
                    os.fsync(handle.fileno())

    def find(self, transaction_id: str) -> dict[str, object] | None:
        """Most recent decision row for ``transaction_id``, or None."""
        for row in reversed(read_decisions(self.path)):
            if row.get("transaction_id") == transaction_id:
                return row
        return None

    def decisions(self) -> list[dict[str, object]]:
        return read_decisions(self.path)


def read_decisions(path: Path) -> list[dict[str, object]]:
    """All decision rows in arrival order; tolerates blank or malformed lines."""
    if not path.exists():
        return []
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and "transaction_id" in row:
            rows.append(row)
    return rows
