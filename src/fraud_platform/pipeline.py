from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Iterable

from .features import StatefulFeatureProcessor
from .models import Decision, Transaction
from .scoring import BaselineRiskScorer


def run_pipeline(transactions: Iterable[Transaction], output_dir: Path) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    processor = StatefulFeatureProcessor()
    scorer = BaselineRiskScorer()
    feature_rows: list[dict[str, object]] = []
    decisions: list[Decision] = []
    duplicate_count = 0

    for transaction in transactions:
        features = processor.process(transaction)
        if features is None:
            duplicate_count += 1
            continue
        feature_rows.append(features.to_dict())
        decisions.append(scorer.score(features))

    with (output_dir / "features.jsonl").open("w", encoding="utf-8") as handle:
        for row in feature_rows:
            handle.write(json.dumps(row) + "\n")
    with (output_dir / "decisions.jsonl").open("w", encoding="utf-8") as handle:
        for decision in decisions:
            handle.write(json.dumps(decision.to_dict()) + "\n")

    counts = Counter(decision.decision for decision in decisions)
    latencies = [decision.latency_ms for decision in decisions]
    metrics = {
        "input_events": len(feature_rows) + duplicate_count,
        "accepted_events": len(feature_rows),
        "duplicate_events": duplicate_count,
        "decision_counts": dict(counts),
        "p50_latency_ms": round(sorted(latencies)[len(latencies) // 2], 4) if latencies else 0.0,
        "max_latency_ms": round(max(latencies), 4) if latencies else 0.0,
    }
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics
