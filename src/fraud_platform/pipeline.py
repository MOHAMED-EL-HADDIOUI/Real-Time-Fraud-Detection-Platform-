from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from .feature_store import FileFeatureStore
from .models import Decision, Transaction
from .scoring import BaselineRiskScorer
from .streaming.processor import CheckpointedStreamProcessor


def run_pipeline(
    transactions: Iterable[Transaction],
    output_dir: Path,
    labels: dict[str, int] | None = None,
    resume: bool = False,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    # A fresh replay always restarts the stream (deterministic full output);
    # ``resume`` continues from the saved checkpoint instead. The checkpoint is
    # saved either way so a live consumer could resume from it.
    stream_processor = CheckpointedStreamProcessor(
        output_dir / "stream_checkpoint", resume_from_checkpoint=resume
    )
    feature_store = FileFeatureStore(output_dir / "latest_features.json")
    scorer = BaselineRiskScorer()
    feature_rows: list[dict[str, object]] = []
    transaction_rows: list[dict[str, object]] = []
    decisions: list[Decision] = []
    duplicate_count = 0
    skipped_count = 0

    for sequence, transaction in enumerate(transactions):
        if sequence <= stream_processor.last_sequence:
            skipped_count += 1
            continue
        features = stream_processor.processor.process(transaction)
        stream_processor.last_sequence = sequence
        stream_processor.save_checkpoint()
        if features is None:
            duplicate_count += 1
            continue
        feature_rows.append(features.to_dict())
        transaction_rows.append(transaction.to_dict())
        feature_store.put(transaction.customer_id, features.to_dict(), flush=False)
        decisions.append(scorer.score(features))
    feature_store.flush()

    with (output_dir / "features.jsonl").open("w", encoding="utf-8") as handle:
        for row in feature_rows:
            handle.write(json.dumps(row) + "\n")
    with (output_dir / "decisions.jsonl").open("w", encoding="utf-8") as handle:
        for decision in decisions:
            handle.write(json.dumps(decision.to_dict()) + "\n")

    # Raw transactions (not features) so batch training re-derives features itself.
    labeled_rows = [
        {"transaction": transaction_row, "label": labels[str(transaction_row["transaction_id"])]}
        for transaction_row in transaction_rows
        if labels and str(transaction_row["transaction_id"]) in labels
    ]
    with (output_dir / "labeled.jsonl").open("w", encoding="utf-8") as handle:
        for row in labeled_rows:
            handle.write(json.dumps(row) + "\n")

    counts = Counter(decision.decision for decision in decisions)
    latencies = [decision.latency_ms for decision in decisions]
    metrics = {
        "input_events": len(feature_rows) + duplicate_count + skipped_count,
        "accepted_events": len(feature_rows),
        "duplicate_events": duplicate_count,
        "skipped_events": skipped_count,
        "labeled_events": len(labeled_rows),
        "decision_counts": dict(counts),
        "p50_latency_ms": round(sorted(latencies)[len(latencies) // 2], 4) if latencies else 0.0,
        "max_latency_ms": round(max(latencies), 4) if latencies else 0.0,
    }
    (output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return metrics
