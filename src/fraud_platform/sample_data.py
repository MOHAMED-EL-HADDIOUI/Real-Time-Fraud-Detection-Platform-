from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .models import Transaction


def sample_transactions() -> list[Transaction]:
    base = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    rows = [
        Transaction("tx-001", "cust-01", base, 42.50, "EUR", "FR", "m-100", "web"),
        Transaction("tx-002", "cust-01", base + timedelta(minutes=1), 65.00, "EUR", "FR", "m-100", "mobile"),
        Transaction("tx-003", "cust-02", base + timedelta(minutes=2), 820.00, "EUR", "DE", "m-200", "web"),
        Transaction("tx-004", "cust-01", base + timedelta(minutes=3), 710.00, "EUR", "US", "m-100", "web"),
        Transaction("tx-005", "cust-03", base + timedelta(minutes=7), 19.90, "EUR", "FR", "m-300", "mobile"),
        Transaction("tx-003", "cust-02", base + timedelta(minutes=2), 820.00, "EUR", "DE", "m-200", "web"),
    ]
    return rows
