from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Callable
from datetime import datetime, timedelta

from .models import Features, Transaction


class StatefulFeatureProcessor:
    """Calculates online-style velocity features without using future events."""

    def __init__(self) -> None:
        self._seen_ids: set[str] = set()
        self._customer_events: dict[str, deque[Transaction]] = defaultdict(deque)
        self._merchant_events: dict[str, deque[Transaction]] = defaultdict(deque)
        self._customer_countries: dict[str, deque[tuple[datetime, str]]] = defaultdict(deque)

    @staticmethod
    def _evict(items: deque[Any], cutoff: datetime, timestamp_getter: Callable[[Any], datetime]) -> None:
        while items and timestamp_getter(items[0]) < cutoff:
            items.popleft()

    def process(self, transaction: Transaction) -> Features | None:
        if transaction.transaction_id in self._seen_ids:
            return None

        self._seen_ids.add(transaction.transaction_id)
        customer_events = self._customer_events[transaction.customer_id]
        merchant_events = self._merchant_events[transaction.merchant_id]
        countries = self._customer_countries[transaction.customer_id]
        five_minutes_ago = transaction.event_time - timedelta(minutes=5)
        one_hour_ago = transaction.event_time - timedelta(hours=1)

        self._evict(customer_events, five_minutes_ago, lambda event: event.event_time)
        self._evict(merchant_events, five_minutes_ago, lambda event: event.event_time)
        self._evict(countries, one_hour_ago, lambda item: item[0])

        known_countries = {country for _, country in countries}
        customer_count = len(customer_events)
        customer_sum = sum(event.amount for event in customer_events)
        merchant_count = len(merchant_events)
        is_new_country = int(transaction.country not in known_countries)

        features = Features(
            transaction_id=transaction.transaction_id,
            customer_id=transaction.customer_id,
            event_time=transaction.event_time,
            amount=transaction.amount,
            customer_txn_count_5m=customer_count,
            customer_amount_sum_5m=round(customer_sum, 2),
            customer_distinct_countries_1h=len(known_countries),
            merchant_txn_count_5m=merchant_count,
            is_new_country=is_new_country,
            is_high_amount=int(transaction.amount >= 500),
        )

        customer_events.append(transaction)
        merchant_events.append(transaction)
        countries.append((transaction.event_time, transaction.country))
        return features
