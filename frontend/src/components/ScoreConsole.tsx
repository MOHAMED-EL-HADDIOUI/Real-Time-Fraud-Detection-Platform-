import { useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import NumberFlow from '@number-flow/react'
import { useStore, dispatchScore } from '../store'
import { decisionBadge, outcomeBadgeKind, ScoreBar, sourceDot } from '../ui'
import { notifyOutcome } from '../toast'
import { randomTransaction, resetSimulatorState, sampleTransactions } from '../lib/sim'
import type { Channel, TransactionEvent } from '../lib/api'
import { clsx } from 'clsx'
import { toast } from 'sonner'

interface FormState {
  transaction_id: string
  customer_id: string
  amount: string
  currency: string
  country: string
  merchant_id: string
  channel: Channel
}

function nowIso(): string {
  return new Date().toISOString()
}

function blankForm(): FormState {
  return {
    transaction_id: `tx-${Math.random().toString(36).slice(2, 8)}`,
    customer_id: 'cust-01',
    amount: '42.50',
    currency: 'EUR',
    country: 'FR',
    merchant_id: 'm-100',
    channel: 'web',
  }
}

function toEvent(form: FormState): TransactionEvent | string {
  const amount = Number(form.amount)
  if (!form.transaction_id.trim()) return 'transaction_id is required'
  if (!form.customer_id.trim()) return 'customer_id is required'
  if (!Number.isFinite(amount) || amount <= 0 || amount > 1_000_000) return 'amount must be a number in (0, 1,000,000]'
  if (!/^[A-Za-z]{3}$/.test(form.currency)) return 'currency must be a 3-letter code'
  if (!/^[A-Za-z]{2}$/.test(form.country)) return 'country must be a 2-letter code'
  return {
    schema_version: '1.0',
    transaction_id: form.transaction_id.trim(),
    customer_id: form.customer_id.trim(),
    event_time: nowIso(),
    amount,
    currency: form.currency.toUpperCase(),
    country: form.country.toUpperCase(),
    merchant_id: form.merchant_id.trim() || 'm-000',
    channel: form.channel,
  }
}

export function ScoreConsole() {
  const [form, setForm] = useState<FormState>(blankForm)
  const [busy, setBusy] = useState(false)
  const streamRef = useRef<number | null>(null)

  const mode = useStore((s) => s.mode)
  const decisions = useStore((s) => s.decisions)
  const streaming = useStore((s) => s.streaming)
  const setStreaming = useStore((s) => s.setStreaming)
  const scoredTotal = useStore((s) => s.kpi.total)
  const latest = decisions[0]

  const set = (patch: Partial<FormState>) => setForm((f) => ({ ...f, ...patch }))

  const scoreOne = async (tx: TransactionEvent) => {
    const row = await dispatchScore(tx)
    if (row) notifyOutcome(row)
  }

  const submit = async (tx?: TransactionEvent) => {
    if (busy) return
    const built = tx ?? toEvent(form)
    if (typeof built === 'string') {
      toast.error('Invalid transaction', { description: built })
      return
    }
    setBusy(true)
    await scoreOne(built)
    setBusy(false)
    // Fresh id for the next manual submission — replay ids must be unique
    if (!tx) set({ transaction_id: `tx-${Math.random().toString(36).slice(2, 8)}` })
  }

  const runSample = async () => {
    if (useStore.getState().mode === 'sim') resetSimulatorState()
    for (const tx of sampleTransactions()) {
      // eslint-disable-next-line no-await-in-loop
      await scoreOne(tx)
      await new Promise((r) => setTimeout(r, 120))
    }
  }

  const toggleStream = () => {
    if (streamRef.current !== null) {
      window.clearInterval(streamRef.current)
      streamRef.current = null
      setStreaming(false)
      return
    }
    setStreaming(true)
    streamRef.current = window.setInterval(() => void scoreOne(randomTransaction()), 900)
  }

  const stopStream = () => {
    if (streamRef.current !== null) {
      window.clearInterval(streamRef.current)
      streamRef.current = null
      setStreaming(false)
    }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[24rem_1fr]">
      {/* Form */}
      <section className="card p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Transaction</h2>
          <span className="chip">
            <span className={clsx('size-1.5 rounded-full', sourceDot[mode === 'api' ? 'api' : 'sim'])} />
            {mode === 'api' ? 'POST /v1/score' : 'local baseline'}
          </span>
        </div>

        <div className="grid grid-cols-1 min-[26rem]:grid-cols-2 gap-3">
          <div className="col-span-2">
            <label className="label" htmlFor="tx-id">Transaction ID</label>
            <input id="tx-id" className="field font-mono text-xs" value={form.transaction_id}
              onChange={(e) => set({ transaction_id: e.target.value })} spellCheck={false} />
          </div>
          <div>
            <label className="label" htmlFor="cust-id">Customer</label>
            <input id="cust-id" className="field font-mono text-xs" value={form.customer_id}
              onChange={(e) => set({ customer_id: e.target.value })} spellCheck={false} />
          </div>
          <div>
            <label className="label" htmlFor="merchant-id">Merchant</label>
            <input id="merchant-id" className="field font-mono text-xs" value={form.merchant_id}
              onChange={(e) => set({ merchant_id: e.target.value })} spellCheck={false} />
          </div>
          <div>
            <label className="label" htmlFor="amount">Amount</label>
            <input id="amount" className="field font-mono text-xs" inputMode="decimal" value={form.amount}
              onChange={(e) => set({ amount: e.target.value })} spellCheck={false} />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="label" htmlFor="currency">CCY</label>
              <input id="currency" className="field font-mono text-xs" value={form.currency}
                onChange={(e) => set({ currency: e.target.value.toUpperCase() })} maxLength={3} spellCheck={false} />
            </div>
            <div>
              <label className="label" htmlFor="country">Country</label>
              <input id="country" className="field font-mono text-xs" value={form.country}
                onChange={(e) => set({ country: e.target.value.toUpperCase() })} maxLength={2} spellCheck={false} />
            </div>
          </div>
          <div className="col-span-2">
            <label className="label" id="channel-label">Channel</label>
            <div className="grid grid-cols-4 gap-1.5" role="group" aria-labelledby="channel-label">
              {(['web', 'mobile', 'pos', 'api'] as const).map((ch) => (
                <button
                  key={ch}
                  onClick={() => set({ channel: ch })}
                  aria-pressed={form.channel === ch}
                  className={clsx(
                    'rounded-lg border px-2 py-1.5 text-xs font-medium transition-colors duration-150',
                    form.channel === ch
                      ? 'border-accent/50 bg-accent/10 text-accent'
                      : 'border-edge bg-panel-2 text-ink-faint hover:text-ink-dim',
                  )}
                >
                  {ch}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-5 space-y-2">
          <button className="btn-primary w-full" onClick={() => void submit()} disabled={busy}>
            {busy ? 'Scoring…' : 'Score transaction'}
          </button>
          <div className="grid grid-cols-2 gap-2">
            <button className="btn-ghost" onClick={() => void runSample()} disabled={busy || streaming}>
              Replay sample
            </button>
            <button className={clsx(streaming && 'btn-danger', !streaming && 'btn-ghost')} onClick={toggleStream}>
              {streaming ? 'Stop stream' : 'Simulate stream'}
            </button>
          </div>
          <p className="pt-1 text-[11px] leading-relaxed text-ink-faint">
            Replay sample sends the 6 fixture transactions from <span className="font-mono">sample_data.py</span> —
            including a duplicate <span className="font-mono">tx-003</span> to exercise idempotency.
          </p>
        </div>
      </section>

      {/* Result */}
      <section className="card relative overflow-hidden p-5">
        <AnimatePresence mode="wait" initial={false}>
          {!latest ? (
            <motion.div
              key="waiting"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="flex h-full min-h-[22rem] flex-col items-center justify-center gap-3 text-center"
            >
              <div className="size-10 rounded-xl border border-edge bg-panel-2" />
              <p className="text-sm text-ink-dim">No decision yet</p>
              <p className="max-w-64 text-xs text-ink-faint">
                Score a transaction, replay the sample, or start the stream simulator.
              </p>
            </motion.div>
          ) : (
            <ResultPanel key={`${latest.ts}-${latest.tx.transaction_id}`} />
          )}
        </AnimatePresence>
        {streaming && (
          <button
            onClick={stopStream}
            className="absolute top-4 right-4 chip cursor-pointer transition-colors hover:border-edge-strong"
          >
            <span className="size-1.5 animate-pulse rounded-full bg-review" /> streaming · {scoredTotal} scored
          </button>
        )}
      </section>
    </div>
  )
}

function ResultPanel() {
  const latest = useStore((s) => s.decisions[0])
  if (!latest) return null
  const { tx, outcome, latency_ms } = latest
  const response = outcome.response
  const badge = decisionBadge({ kind: outcomeBadgeKind(outcome) })
  const isDuplicate = response?.duplicate ?? false

  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.985 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="font-mono text-xs text-ink-faint">{tx.transaction_id}</p>
          <p className="mt-0.5 text-sm text-ink-dim">
            {tx.customer_id} · {tx.merchant_id} · {tx.country} · {tx.channel}
          </p>
        </div>
        <span className={badge}>{labelFor(outcome)}</span>
      </div>

      {response && !isDuplicate ? (
        <div className="mt-8 grid gap-8">
          <div className="flex items-end justify-between gap-6">
            <div>
              <p className="label">Fraud score</p>
              <NumberFlow
                value={response.fraud_score}
                format={{ minimumFractionDigits: 3, maximumFractionDigits: 3 }}
                className="text-5xl font-semibold tracking-tight tabular-nums"
              />
            </div>
            <ScoreBar score={response.fraud_score} decision={response.decision} />
          </div>

          <div className="grid grid-cols-3 gap-3">
            <Fact label="Amount">
              {tx.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })} {tx.currency}
            </Fact>
            <Fact label="Model">{response.model_version}</Fact>
            <Fact label="Latency">
              <NumberFlow value={Math.round(latency_ms * 10) / 10} suffix="ms" format={{ maximumFractionDigits: 1 }} />
            </Fact>
          </div>

          {outcome.source === 'sim' && (
            <p className="rounded-lg border border-review/20 bg-review/5 px-3 py-2 text-xs text-review/90">
              Simulated locally — baseline rules mirrored from <span className="font-mono">scoring.py</span>. Connect the
              API for the real decision path.
            </p>
          )}
        </div>
      ) : (
        <div className="mt-10">
          <p className="text-sm leading-relaxed text-ink-dim">
            {outcome.source === 'error'
              ? outcome.error
              : 'This transaction_id was already processed. The original decision was replayed — velocity counters are unchanged.'}
          </p>
        </div>
      )}
    </motion.div>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border border-edge bg-panel-2 px-3 py-2.5">
      <p className="label !mb-0.5">{label}</p>
      <p className="truncate text-sm text-ink tabular-nums">{children}</p>
    </div>
  )
}

function labelFor(outcome: { response: { decision: string; duplicate?: boolean } | null; source: string }): string {
  if (outcome.source === 'error') return 'Error'
  if (!outcome.response || outcome.response.duplicate) return 'Duplicate'
  const map: Record<string, string> = { approve: 'Approve', review: 'Review', decline: 'Decline' }
  return map[outcome.response.decision] ?? outcome.response.decision
}
