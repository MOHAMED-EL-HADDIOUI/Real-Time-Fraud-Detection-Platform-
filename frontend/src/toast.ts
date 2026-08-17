import { toast } from 'sonner'
import type { DecisionRow } from './store'

/** Standardized toasts for score outcomes — one style, predictable placement. */
export function notifyOutcome(row: DecisionRow): void {
  const { outcome, tx } = row
  if (outcome.source === 'error') {
    toast.error('Scoring failed', {
      description: outcome.error,
    })
    return
  }
  if (!outcome.response) {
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
