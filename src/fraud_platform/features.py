from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, Callable
from datetime import datetime, timedelta

from .models import Features, Transaction


class StatefulFeatureProcessor:
    """Calculates online-style velocity features without using future events.

    Memory is bounded: each entity's sliding windows evict expired events, a
    periodic sweep drops entities whose windows are fully empty, and the
    duplicate id set keeps at most ``max_seen_ids`` ids in arrival order.
    Evicting a seen id trades away duplicate protection for that id after it
    has left every window — the documented trade-off for bounded state.
    """

    def __init__(
        self,
        max_seen_ids: int = 100_000,
        max_events_per_entity: int = 10_000,
        sweep_interval: int = 1_000,
    ) -> None:
        self.max_seen_ids = max_seen_ids
        self.max_events_per_entity = max_events_per_entity
        self.sweep_interval = sweep_interval
        self._seen_ids: set[str] = set()
        self._seen_order: deque[str] = deque()
        self._sweep_counter = 0
        self._latest_event_time: datetime | None = None
        self._customer_events: dict[str, deque[Transaction]] = defaultdict(deque)
        self._merchant_events: dict[str, deque[Transaction]] = defaultdict(deque)
        self._customer_countries: dict[str, deque[tuple[datetime, str]]] = defaultdict(deque)

    @staticmethod
    def _evict(items: deque[Any], cutoff: datetime, timestamp_getter: Callable[[Any], datetime]) -> None:
        while items and timestamp_getter(items[0]) < cutoff:
            items.popleft()

    @staticmethod
    def _cap(items: deque[Any], max_items: int) -> None:
        while len(items) > max_items:
            items.popleft()

    def _forget_oldest_seen_id(self) -> None:
        while len(self._seen_order) >= self.max_seen_ids:
            oldest = self._seen_order.popleft()
            self._seen_ids.discard(oldest)

    def process(self, transaction: Transaction) -> Features | None:
        if transaction.transaction_id in self._seen_ids:
            return None

        self._forget_oldest_seen_id()
        self._seen_ids.add(transaction.transaction_id)
        self._seen_order.append(transaction.transaction_id)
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
        self._cap(customer_events, self.max_events_per_entity)
        self._cap(merchant_events, self.max_events_per_entity)
        self._cap(countries, self.max_events_per_entity)

        self._latest_event_time = transaction.event_time
        self._sweep_counter += 1
        if self._sweep_counter >= self.sweep_interval:
            self._sweep_counter = 0
            self._sweep_expired()
        return features

    def _sweep_expired(self) -> None:
        """Drop entities whose windows are fully expired.

        Runs every ``sweep_interval`` events instead of per event, so an idle
        entity keeps its windows until the next sweep.
        """
        now = self._latest_event_time
        if now is None:
            return
        five_minutes_ago = now - timedelta(minutes=5)
        one_hour_ago = now - timedelta(hours=1)
        for key in [key for key, events in self._customer_events.items()
                    if not events or events[-1].event_time < five_minutes_ago]:
            self._customer_events.pop(key, None)
        for key in [key for key, events in self._merchant_events.items()
                    if not events or events[-1].event_time < five_minutes_ago]:
            self._merchant_events.pop(key, None)
        for key in [key for key, entries in self._customer_countries.items()
                    if not entries or entries[-1][0] < one_hour_ago]:
            self._customer_countries.pop(key, None)
