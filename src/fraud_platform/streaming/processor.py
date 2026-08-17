from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from ..features import StatefulFeatureProcessor
from ..models import Transaction


class CheckpointedStreamProcessor:
    """Local reference adapter for a Kinesis/Flink keyed stream processor."""

    def __init__(self, checkpoint_path: Path) -> None:
        self.checkpoint_path = checkpoint_path
        self.processor = StatefulFeatureProcessor()
        self.last_sequence = self._load_checkpoint()

    def process_records(self, records: Iterable[tuple[int, Transaction]]) -> list[dict[str, object]]:
        output: list[dict[str, object]] = []
        for sequence, transaction in records:
            if sequence <= self.last_sequence:
                continue
            features = self.processor.process(transaction)
            self.last_sequence = sequence
            self._save_checkpoint()
            if features is not None:
                output.append(features.to_dict())
        return output

    def _load_checkpoint(self) -> int:
        if not self.checkpoint_path.exists():
            return -1
        return int(self.checkpoint_path.read_text(encoding="utf-8"))

    def _save_checkpoint(self) -> None:
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        self.checkpoint_path.write_text(str(self.last_sequence), encoding="utf-8")


def write_stream_output(rows: list[dict[str, object]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
