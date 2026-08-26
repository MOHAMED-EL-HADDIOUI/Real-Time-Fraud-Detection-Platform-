// Offline scoring that mirrors the backend exactly, so the console stays usable
// when the API is not running:
//   - features: src/fraud_platform/features.py (StatefulFeatureProcessor)
//   - scoring:  src/fraud_platform/scoring.py  (BaselineRiskScorer)
// Keep coefficients/thresholds in sync with those files.

import type { DecisionKind, ScoreResponse, TransactionEvent } from './api'

const REVIEW_THRESHOLD = 0.35
const DECLINE_THRESHOLD = 0.7
export const HIGH_AMOUNT = 500

export const MODEL_VERSION_SIM = 'baseline-v1-sim'

const MIN = 60_000
const WINDOW_5M = 5 * MIN
const WINDOW_1H = 60 * MIN

// FX snapshot mirrored from src/fraud_platform/features.py (FX_TO_EUR).
// Amounts are normalized to EUR so the high-amount threshold means
// ">= 500 EUR equivalent" regardless of currency.
const FX_TO_EUR: Record<string, number> = {
  USD: 0.92,
  GBP: 1.17,
  CHF: 1.06,
  CAD: 0.66,
  AUD: 0.6,
  JPY: 0.0058,
  CNY: 0.13,
  INR: 0.011,
  BRL: 0.16,
  MXN: 0.052,
  SEK: 0.088,
  NOK: 0.085,
  DKK: 0.134,
  PLN: 0.23,
  TRY: 0.028,
  ZAR: 0.051,
  AED: 0.25,
  SAR: 0.245,
}
const FALLBACK_FX_RATE = 1

function toEurAmount(amount: number, currency: string): number {
  const rate = FX_TO_EUR[currency.toUpperCase()] ?? FALLBACK_FX_RATE
  return Math.round(amount * rate * 1e6) / 1e6
}

// Same memory bounds as StatefulFeatureProcessor. Forgetting a seen id only
// trades away duplicate protection after it left every window.
const MAX_SEEN_IDS = 100_000
const MAX_EVENTS_PER_ENTITY = 10_000

const seen = new Set<string>()
const seenOrder: string[] = []
const customerEvents = new Map<string, { time: number; amount: number }[]>()
const merchantEvents = new Map<string, { time: number; amount: number }[]>()
const customerCountries = new Map<string, { time: number; country: string }[]>()

function evict<T extends { time: number }>(events: T[], cutoff: number): void {
  while (events.length > 0 && events[0].time < cutoff) events.shift()
}

function cap<T>(events: T[]): void {
  while (events.length > MAX_EVENTS_PER_ENTITY) events.shift()
}

function windowOf<K>(map: Map<K, { time: number; amount: number }[]>, key: K): { time: number; amount: number }[] {
  const list = map.get(key) ?? []
  map.set(key, list)
  return list
}

function countriesOf(key: string): { time: number; country: string }[] {
  const list = customerCountries.get(key) ?? []
  customerCountries.set(key, list)
  return list
}

export function resetSimulatorState(): void {
  seen.clear()
  seenOrder.length = 0
  customerEvents.clear()
  merchantEvents.clear()
  customerCountries.clear()
}

/** Returns null for duplicates, matching StatefulFeatureProcessor.process. */
export function scoreLocal(tx: TransactionEvent): ScoreResponse | null {
  const started = performance.now()
  if (seen.has(tx.transaction_id)) return null
  // Bound the dedup set FIFO, oldest first — same trade-off as the backend.
  while (seenOrder.length >= MAX_SEEN_IDS) {
    const oldest = seenOrder.shift()
    if (oldest !== undefined) seen.delete(oldest)
  }
  seen.add(tx.transaction_id)
  seenOrder.push(tx.transaction_id)

  const t = Date.parse(tx.event_time)
  const customers = windowOf(customerEvents, tx.customer_id)
  const merchants = windowOf(merchantEvents, tx.merchant_id)
  const countries = countriesOf(tx.customer_id)

  evict(customers, t - WINDOW_5M)
  evict(merchants, t - WINDOW_5M)
  evict(countries, t - WINDOW_1H)

  // Features computed BEFORE the current event is appended (point-in-time correct)
  const known = new Set(countries.map((c) => c.country))
  const amountEur = toEurAmount(tx.amount, tx.currency)
  const count5m = customers.length
  const sum5m = customers.reduce((acc, e) => acc + e.amount, 0)
  const distinctCountries1h = known.size
  const merchant5m = merchants.length
  const isNewCountry = known.has(tx.country) ? 0 : 1
  const isHighAmount = amountEur >= HIGH_AMOUNT ? 1 : 0

  customers.push({ time: t, amount: amountEur })
  merchants.push({ time: t, amount: amountEur })
  countries.push({ time: t, country: tx.country })
  cap(customers)
  cap(merchants)
  cap(countries)

  // BaselineRiskScorer._score_value, verbatim coefficients
  const raw =
    0.08 * Math.min(count5m, 10) +
    0.002 * Math.min(sum5m, 1000) +
    0.18 * Math.min(distinctCountries1h, 3) +
    0.08 * Math.min(merchant5m, 8) +
    0.28 * isNewCountry +
    0.25 * isHighAmount
  const fraudScore = Math.min(raw, 0.99)

  const decision: DecisionKind =
    fraudScore >= DECLINE_THRESHOLD ? 'decline' : fraudScore >= REVIEW_THRESHOLD ? 'review' : 'approve'

  return {
    transaction_id: tx.transaction_id,
    fraud_score: Math.round(fraudScore * 1e6) / 1e6,
    decision,
    model_version: MODEL_VERSION_SIM,
    latency_ms: Math.round((performance.now() - started) * 100) / 100,
  }
}

/** Sample data mirroring src/fraud_platform/sample_data.py (incl. the tx-003 duplicate). */
export function sampleTransactions(): TransactionEvent[] {
  const base = Date.UTC(2026, 0, 15, 12, 0, 0)
  const row = (
    transaction_id: string,
    customer_id: string,
    minutes: number,
    amount: number,
    country: string,
    merchant_id: string,
    channel: TransactionEvent['channel'],
  ): TransactionEvent => ({
    schema_version: '1.0',
    transaction_id,
    customer_id,
    event_time: new Date(base + minutes * MIN).toISOString(),
    amount,
    currency: 'EUR',
    country,
    merchant_id,
    channel,
  })
  return [
    row('tx-001', 'cust-01', 0, 42.5, 'FR', 'm-100', 'web'),
    row('tx-002', 'cust-01', 1, 65.0, 'FR', 'm-100', 'mobile'),
    row('tx-003', 'cust-02', 2, 820.0, 'DE', 'm-200', 'web'),
    row('tx-004', 'cust-01', 3, 710.0, 'US', 'm-100', 'web'),
    row('tx-005', 'cust-03', 7, 19.9, 'FR', 'm-300', 'mobile'),
    row('tx-003', 'cust-02', 2, 820.0, 'DE', 'm-200', 'web'),
  ]
}

let counter = 0

const CUSTOMERS = ['cust-01', 'cust-02', 'cust-03', 'cust-07', 'cust-12']
const MERCHANTS = ['m-100', 'm-200', 'm-300', 'm-410', 'm-520']
const COUNTRIES = ['FR', 'DE', 'ES', 'IT', 'US', 'GB', 'NL', 'BR']
const CHANNELS: TransactionEvent['channel'][] = ['web', 'mobile', 'pos', 'api']

function pick<T>(items: T[]): T {
  return items[Math.floor(Math.random() * items.length)]
}

/** Plausible synthetic transaction for stream simulation. */
export function randomTransaction(): TransactionEvent {
  counter += 1
  const risky = Math.random() < 0.18
  const amount = risky
    ? Math.round((400 + Math.random() * 2600) * 100) / 100
    : Math.round((5 + Math.random() * 380) * 100) / 100
  return {
    schema_version: '1.0',
    transaction_id: `sim-${Date.now().toString(36)}-${counter}`,
    customer_id: pick(CUSTOMERS),
    event_time: new Date().toISOString(),
    amount,
    currency: 'EUR',
    country: risky ? pick(['US', 'BR', 'NG']) : pick(COUNTRIES),
    merchant_id: pick(MERCHANTS),
    channel: pick(CHANNELS),
  }
}
