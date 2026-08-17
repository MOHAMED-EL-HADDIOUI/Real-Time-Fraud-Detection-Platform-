from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any


class FileFeatureStore:
    """Local stand-in for DynamoDB/SageMaker Feature Store with atomic persistence."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))

    def put(self, entity_id: str, features: dict[str, Any], flush: bool = True) -> None:
        self._data[entity_id] = features
        if flush:
            self._flush()

    def flush(self) -> None:
        self._flush()

    def get(self, entity_id: str) -> dict[str, Any] | None:
        return self._data.get(entity_id)

    def _flush(self) -> None:
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as handle:
            json.dump(self._data, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
            temporary_path = Path(handle.name)
        temporary_path.replace(self.path)
