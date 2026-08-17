from __future__ import annotations

import math
from collections import Counter
from typing import Iterable


def population_stability_index(reference: Iterable[float], current: Iterable[float], bins: int = 10) -> float:
    reference_values = list(reference)
    current_values = list(current)
    if not reference_values or not current_values:
        return 0.0
    lower = min(reference_values + current_values)
    upper = max(reference_values + current_values)
    if lower == upper:
        return 0.0
    width = (upper - lower) / bins

    def distribution(values: list[float]) -> list[float]:
        counts = Counter(min(int((value - lower) / width), bins - 1) for value in values)
        total = len(values)
        return [(counts[index] + 0.5) / (total + 0.5 * bins) for index in range(bins)]

    ref_dist = distribution(reference_values)
    cur_dist = distribution(current_values)
    return round(sum((current_share - ref_share) * math.log(current_share / ref_share) for ref_share, current_share in zip(ref_dist, cur_dist)), 6)


def missing_rate(rows: Iterable[dict[str, object]], required_fields: Iterable[str]) -> dict[str, float]:
    materialized = list(rows)
    total = len(materialized)
    if total == 0:
        return {field: 0.0 for field in required_fields}
    return {
        field: round(sum(1 for row in materialized if row.get(field) in (None, "")) / total, 6)
        for field in required_fields
    }


def drift_alert(psi: float, threshold: float = 0.20) -> dict[str, object]:
    return {"psi": psi, "threshold": threshold, "status": "alert" if psi >= threshold else "ok"}
