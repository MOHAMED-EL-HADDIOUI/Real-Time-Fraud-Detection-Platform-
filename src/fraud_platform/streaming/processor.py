from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..features import StatefulFeatureProcessor
from ..models import Transaction


class CheckpointedStreamProcessor:
    """Local reference adapter for a Kinesis/Flink keyed stream processor."""

    def __init__(self, checkpoint_path: Path, resume_from_checkpoint: bool = True) -> None:
        self.checkpoint_path = checkpoint_path
        self.processor = StatefulFeatureProcessor()
        # A fresh local replay always restarts the stream (deterministic full
        # output); a live consumer sets ``resume_from_checkpoint`` to skip
        # records it already processed.
        self.last_sequence = self._load_checkpoint() if resume_from_checkpoint else -1

    def process_records(self, records: Iterable[tuple[int, Transaction]]) -> list[dict[str, object]]:
        output: list[dict[str, object]] = []
        for sequence, transaction in records:
            if sequence <= self.last_sequence:
                continue
            features = self.processor.process(transaction)
            self.last_sequence = sequence
            self.save_checkpoint()
            if features is not None:
                output.append(features.to_dict())
        return output

    def _load_checkpoint(self) -> int:
        if not self.checkpoint_path.exists():
            return -1
        return int(self.checkpoint_path.read_text(encoding="utf-8"))

    def save_checkpoint(self) -> None:
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic replace, so a crash mid-write cannot leave a torn checkpoint.
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.checkpoint_path.parent, delete=False) as handle:
            handle.write(str(self.last_sequence))
            handle.flush()
            os.fsync(handle.fileno())
            temporary_path = Path(handle.name)
        temporary_path.replace(self.checkpoint_path)


def write_stream_output(rows: list[dict[str, object]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")
