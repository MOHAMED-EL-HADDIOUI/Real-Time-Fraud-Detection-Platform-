from __future__ import annotations

import argparse
import json
from pathlib import Path

from .drift import drift_alert, population_stability_index


def load_values(path: Path, field: str) -> list[float]:
    values: list[float] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line).get(field)
            if value is not None:
                values.append(float(value))
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare feature distributions")
    parser.add_argument("reference", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--field", default="amount")
    parser.add_argument("--threshold", type=float, default=0.20)
    args = parser.parse_args()
    psi = population_stability_index(load_values(args.reference, args.field), load_values(args.current, args.field))
    print(json.dumps({"field": args.field, **drift_alert(psi, args.threshold)}, indent=2))


if __name__ == "__main__":
    main()
