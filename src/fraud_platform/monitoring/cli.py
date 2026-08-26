from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from .drift import categorical_distance, drift_alert, population_stability_index


def _rows(path: Path) -> list[dict[str, object]]:
    """Parsed JSONL rows; blank and malformed lines are skipped."""
    rows: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def load_values(path: Path, field: str) -> list[float]:
    values: list[float] = []
    for row in _rows(path):
        value = row.get(field)
        if isinstance(value, (int, float)):
            values.append(float(value))
    return values


def load_strings(path: Path, field: str) -> list[str]:
    values: list[str] = []
    for row in _rows(path):
        value = row.get(field)
        if value is not None:
            values.append(str(value))
    return values


def snapshot_features(reference_path: Path, source_path: Path) -> None:
    """Copy the current feature set to become the drift reference baseline."""
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_path, reference_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare feature distributions")
    parser.add_argument("reference", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument(
        "--field",
        action="append",
        dest="fields",
        default=None,
        help="Numeric feature to compare; repeatable (default: amount)",
    )
    parser.add_argument(
        "--categorical",
        action="append",
        dest="categorical_fields",
        default=None,
        help="Non-numeric field to compare via total variation distance; repeatable (e.g. decision)",
    )
    parser.add_argument("--threshold", type=float, default=0.20)
    parser.add_argument(
        "--snapshot-of",
        type=Path,
        default=None,
        help="Copy this file onto <reference> before comparing, then exit",
    )
    args = parser.parse_args()
    if args.snapshot_of is not None:
        snapshot_features(args.reference, args.snapshot_of)
        print(json.dumps({"snapshot": str(args.reference), "source": str(args.snapshot_of)}, indent=2))
        return
    fields = args.fields or (["amount"] if not args.categorical_fields else [])
    checks = []
    for field in fields:
        psi = population_stability_index(
            load_values(args.reference, field), load_values(args.current, field)
        )
        checks.append({"field": field, **drift_alert(psi, args.threshold)})
    for field in args.categorical_fields or []:
        distance = categorical_distance(
            load_strings(args.reference, field), load_strings(args.current, field)
        )
        checks.append({"field": field, **drift_alert(distance, args.threshold)})
    # Overall status is the worst across monitored fields.
    overall = "alert" if any(check["status"] == "alert" for check in checks) else "ok"
    print(json.dumps({"status": overall, "threshold": args.threshold, "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
