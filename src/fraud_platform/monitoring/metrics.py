from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from threading import Lock

DEFAULT_LATENCY_BUCKETS_MS = (1, 5, 10, 25, 50, 100, 250, 500, 1000)


@dataclass
class _Histogram:
    """Cumulative-bucket histogram in Prometheus exposition format."""

    buckets: tuple[float, ...]
    counts: list[int] = field(default_factory=list)
    total: float = 0.0
    count: int = 0

    def __post_init__(self) -> None:
        if not self.counts:
            self.counts = [0] * (len(self.buckets) + 1)

    def observe(self, value: float) -> None:
        for index in range(len(self.counts)):
            edge = self.buckets[index] if index < len(self.buckets) else float("inf")
            if value <= edge:
                self.counts[index] += 1
        self.total += value
        self.count += 1


class MetricsRegistry:
    """Thread-safe in-process metrics with Prometheus-format exposition.

    Counters and gauges are exposed with ``# TYPE`` comments; histograms emit
    the standard ``_bucket{le=...}`` / ``_sum`` / ``_count`` series so latency
    percentiles can be computed server-side by any Prometheus-compatible
    scraper.
    """

    def __init__(self, latency_buckets: tuple[float, ...] = DEFAULT_LATENCY_BUCKETS_MS) -> None:
        self._lock = Lock()
        self._latency_buckets = latency_buckets
        self._counters: Counter[str] = Counter()
        self._gauges: dict[str, float] = {}
        self._histograms: dict[str, _Histogram] = {}

    def increment(self, name: str, value: int = 1) -> None:
        with self._lock:
            self._counters[name] += value

    def set_gauge(self, name: str, value: float) -> None:
        with self._lock:
            self._gauges[name] = value

    def observe(self, name: str, value: float, buckets: tuple[float, ...] | None = None) -> None:
        edges = buckets if buckets is not None else self._latency_buckets
        with self._lock:
            histogram = self._histograms.setdefault(name, _Histogram(edges))
            histogram.observe(value)

    def prometheus(self) -> str:
        lines: list[str] = []
        typed_families: set[str] = set()

        def type_line(name_with_labels: str, metric_type: str) -> None:
            # ``# TYPE`` refers to the metric family (no label selectors) and
            # is emitted once per family.
            family = name_with_labels.split("{", 1)[0]
            if family not in typed_families:
                typed_families.add(family)
                lines.append(f"# TYPE {family} {metric_type}")

        with self._lock:
            for name, counter_value in sorted(self._counters.items()):
                type_line(name, "counter")
                lines.append(f"{name} {counter_value}")
            for name, gauge_value in sorted(self._gauges.items()):
                type_line(name, "gauge")
                lines.append(f"{name} {gauge_value}")
            for name, histogram in sorted(self._histograms.items()):
                type_line(name, "histogram")
                for index, edge in enumerate(histogram.buckets):
                    lines.append(f'{name}_bucket{{le="{edge}"}} {histogram.counts[index]}')
                lines.append(f'{name}_bucket{{le="+Inf"}} {histogram.counts[-1]}')
                lines.append(f"{name}_sum {histogram.total}")
                lines.append(f"{name}_count {histogram.count}")
        return "\n".join(lines) + "\n"


registry = MetricsRegistry()
