import { toast } from 'sonner'
import type { DecisionRow } from './store'

const ERROR_COALESCE_MS = 4000

let lastError: { message: string; at: number } | null = null

/** Standardized toasts for score outcomes — one style, predictable placement. */
export function notifyOutcome(row: DecisionRow): void {
  const { outcome, tx } = row
  if (outcome.source === 'error') {
    // Coalesce identical failures (e.g. a stream ticking against a dead API)
    // so an outage produces one toast, not one per tick.
    const message = outcome.error ?? 'Unknown error'
    const now = Date.now()
    if (lastError && lastError.message === message && now - lastError.at < ERROR_COALESCE_MS) return
    lastError = { message, at: now }
    toast.error('Scoring failed', {
      description: message,
    })
    return
  }
  if (!outcome.response || outcome.response.duplicate) {
    toast.warning('Duplicate transaction', {
      description: `${tx.transaction_id} was already processed — velocity counters untouched.`,
    })
    return
  }
  const { decision, fraud_score, model_version, latency_ms } = outcome.response
  const description = `Score ${(fraud_score * 100).toFixed(1)} · ${model_version} · ${latency_ms.toFixed(1)}ms${
    outcome.source === 'sim' ? ' · simulated' : ''
  }`
  if (decision === 'decline') toast.error(`Declined ${tx.transaction_id}`, { description })
  else if (decision === 'review') toast.warning(`Review ${tx.transaction_id}`, { description })
  else toast.success(`Approved ${tx.transaction_id}`, { description })
}
