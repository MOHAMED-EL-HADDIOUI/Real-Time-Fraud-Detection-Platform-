"""Deterministic synthetic labeled data for batch training.

The shipped ``data/sample_labeled.jsonl`` fixture holds only 4 rows, so training
on it reports a degenerate ROC-AUC of 1.0 and teaches nothing. This module
generates a realistic mix of legitimate and fraudulent transactions — with
deliberately overlapping feature distributions — so batch training and
evaluation exercise real signal.

Only raw transactions (with labels) are emitted; batch training re-derives the
temporal features via ``StatefulFeatureProcessor``, preserving online/batch
feature parity. The generator is fully seeded, so a given seed always yields the
same dataset.

Caveat: the injected fraud bursts intentionally use the same signals the
features capture (velocity, new country, high amount), so evaluation metrics on
this data validate the training pipeline end to end — they are not an estimate
of production detection performance.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

COUNTRIES = ["FR", "DE", "ES", "IT", "GB", "CA", "US", "BR", "NG", "JP"]
HOME_COUNTRIES = COUNTRIES[:6]
CHANNELS = ["web", "mobile", "pos", "api"]


def generate_synthetic_events(
    n_customers: int = 40,
    events_per_customer: int = 45,
    fraud_customer_rate: float = 0.30,
    fraud_burst_min: int = 2,
    fraud_burst_max: int = 4,
    seed: int = 7,
    start: datetime | None = None,
    window_hours: float = 72.0,
) -> list[dict[str, object]]:
    """Return labeled ``{"transaction": ..., "label": ...}`` rows in event order.

    Fraud is injected as a short burst of rapid transactions late in each
    targeted customer's history, mixing high amounts and new countries. Noise is
    added so the classes overlap: some legitimate transactions travel to a new
    country or make a large purchase, and some fraud stays in-country with a
    moderate amount. This keeps the problem learnable but not perfectly
    separable.
    """
    rng = random.Random(seed)
    base = start or datetime(2026, 2, 1, tzinfo=UTC)
    window_seconds = int(window_hours * 3600)
    merchants = [f"m-{i:03d}" for i in range(1, 41)]
    rows: list[tuple[datetime, dict[str, object], int]] = []
    tx_counter = 0

    def next_id() -> str:
        nonlocal tx_counter
        tx_counter += 1
        return f"syn-{tx_counter:06d}"

    customer_ids = [f"cust-{i:03d}" for i in range(1, n_customers + 1)]
    fraud_customers = set(rng.sample(customer_ids, max(1, int(n_customers * fraud_customer_rate))))

    for cust in customer_ids:
        home_country = rng.choice(HOME_COUNTRIES)
        home_merchants = rng.sample(merchants, rng.randint(1, 3))
        typical_amount = rng.uniform(15.0, 120.0)

        def make_row_for(event_time: datetime, amount: float, country: str, merchant_id: str, channel: str, label: int) -> None:
            transaction = {
                "transaction_id": next_id(),
                "customer_id": cust,  # noqa: B023 - only invoked within the same loop iteration
                "event_time": event_time.isoformat(),
                "amount": round(amount, 2),
                "currency": "EUR",
                "country": country,
                "merchant_id": merchant_id,
                "channel": channel,
            }
            rows.append((event_time, transaction, label))

        # Legitimate history spread across most of the window.
        for _ in range(events_per_customer):
            event_time = base + timedelta(seconds=rng.uniform(0, window_seconds * 0.9))
            traveling = rng.random() < 0.10
            country = rng.choice(COUNTRIES) if traveling else home_country
            big_purchase = rng.random() < 0.05
            amount = (
                typical_amount * rng.uniform(6.0, 15.0)
                if big_purchase
                else rng.lognormvariate(0.0, 0.45) * typical_amount
            )
            merchant_id = rng.choice(home_merchants) if rng.random() < 0.9 else rng.choice(merchants)
            channel = rng.choice(CHANNELS)
            make_row_for(event_time, amount, country, merchant_id, channel, 0)

        # Fraud burst late in the window, after history has accumulated.
        if cust in fraud_customers:
            burst_start = base + timedelta(seconds=rng.uniform(window_seconds * 0.55, window_seconds * 0.95))
            burst_len = rng.randint(fraud_burst_min, fraud_burst_max)
            for _ in range(burst_len):
                event_time = burst_start + timedelta(seconds=rng.uniform(0, 120))
                new_country = rng.random() < 0.85
                country = rng.choice([c for c in COUNTRIES if c != home_country]) if new_country else home_country
                high_amount = rng.random() < 0.70
                amount = rng.uniform(500.0, 3000.0) if high_amount else rng.uniform(80.0, 400.0)
                merchant_id = rng.choice(merchants) if rng.random() < 0.6 else rng.choice(home_merchants)
                channel = rng.choice(["web", "api"]) if rng.random() < 0.7 else rng.choice(CHANNELS)
                make_row_for(event_time, amount, country, merchant_id, channel, 1)

    rows.sort(key=lambda item: item[0])
    return [{"transaction": transaction, "label": label} for _, transaction, label in rows]


def write_events(rows: list[dict[str, object]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, separators=(",", ":")) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic synthetic labeled transactions")
    parser.add_argument("--output", type=Path, default=Path("artifacts/synthetic_labeled.jsonl"))
    parser.add_argument("--customers", type=int, default=40)
    parser.add_argument("--events-per-customer", type=int, default=45)
    parser.add_argument("--fraud-customer-rate", type=float, default=0.30)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    rows = generate_synthetic_events(
        n_customers=args.customers,
        events_per_customer=args.events_per_customer,
        fraud_customer_rate=args.fraud_customer_rate,
        seed=args.seed,
    )
    write_events(rows, args.output)
    fraud = sum(1 for row in rows if row["label"] == 1)
    print(f"wrote {len(rows)} rows ({fraud} fraud, {len(rows) - fraud} legit) to {args.output}")


if __name__ == "__main__":
    main()
