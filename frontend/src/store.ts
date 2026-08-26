import { create } from 'zustand'
import { checkHealth, scoreTransaction, sendFeedback } from './lib/api'
import { scoreLocal } from './lib/sim'
import type { HealthResponse, ScoreOutcome, ScoreResponse, TransactionEvent } from './lib/api'

export type Mode = 'api' | 'sim'
export type View = 'score' | 'dashboard'
export type ConnState = 'unknown' | 'checking' | 'connected' | 'offline'

export interface DecisionRow {
  tx: TransactionEvent
  outcome: ScoreOutcome
  ts: number // wall-clock time the decision was recorded
  feedback?: 0 | 1
  latency_ms: number // total request latency incl. network
}

interface AppState {
  baseUrl: string
  apiKey: string
  mode: Mode
  view: View
  conn: ConnState
  health: HealthResponse | null
  /** True while the stream simulator is running — surfaced in the header. */
  streaming: boolean

  decisions: DecisionRow[]
  kpi: {
    total: number
    approved: number
    review: number
    declined: number
    flagged: number
    duplicates: number
    latencySum: number
    latencyCount: number
  }

  setBaseUrl: (url: string) => void
  setApiKey: (key: string) => void
  setMode: (mode: Mode) => void
  setView: (view: View) => void
  setStreaming: (streaming: boolean) => void
  checkConn: () => Promise<void>

  recordDecision: (tx: TransactionEvent, outcome: ScoreOutcome, latencyMs: number) => void
  setFeedback: (transactionId: string, label: 0 | 1) => Promise<boolean>
  clearFeed: () => void
}

const MAX_DECISIONS = 500
const MAX_BUCKETS = 24
const BUCKET_MS = 30_000

interface Bucket {
  t: number
  total: number
  flagged: number
  scoreSum: number
}

export const buckets: Bucket[] = []
let lastBucketTime = -1

function pushBucket(outcome: ScoreOutcome): void {
  const now = Date.now()
  const t = Math.floor(now / BUCKET_MS) * BUCKET_MS
  if (lastBucketTime !== t) {
    buckets.push({ t, total: 0, flagged: 0, scoreSum: 0 })
    if (buckets.length > MAX_BUCKETS) buckets.shift()
    lastBucketTime = t
  }
  const bucket = buckets[buckets.length - 1]
  bucket.total += 1
  // Duplicate replays carry a decision but no new evidence — exclude them.
  if (outcome.response && !outcome.response.duplicate) {
    if (outcome.response.decision !== 'approve') bucket.flagged += 1
    bucket.scoreSum += outcome.response.fraud_score
  }
}

export const useStore = create<AppState>((set, get) => ({
  baseUrl: localStorage.getItem('fraud.baseUrl') ?? 'http://localhost:8080',
  apiKey: localStorage.getItem('fraud.apiKey') ?? '',
  mode: 'api',
  view: 'score',
  conn: 'unknown',
  health: null,
  streaming: false,

  decisions: [],
  kpi: {
    total: 0,
    approved: 0,
    review: 0,
    declined: 0,
    flagged: 0,
    duplicates: 0,
    latencySum: 0,
    latencyCount: 0,
  },

  setBaseUrl: (baseUrl) => {
    localStorage.setItem('fraud.baseUrl', baseUrl)
    set({ baseUrl, conn: 'unknown', health: null })
  },
  setApiKey: (apiKey) => {
    localStorage.setItem('fraud.apiKey', apiKey)
    set({ apiKey })
  },
  setMode: (mode) => set({ mode }),
  setView: (view) => set({ view }),
  setStreaming: (streaming) => set({ streaming }),

  checkConn: async () => {
    const { baseUrl } = get()
    set({ conn: 'checking' })
    try {
      const health = await checkHealth(baseUrl)
      set({ conn: 'connected', health })
    } catch {
      set({ conn: 'offline', health: null })
    }
  },

  recordDecision: (tx, outcome, latencyMs) => {
    pushBucket(outcome)
    set((state) => {
      const row: DecisionRow = { tx, outcome, ts: Date.now(), latency_ms: latencyMs }
      const decisions = [row, ...state.decisions]
      if (decisions.length > MAX_DECISIONS) decisions.length = MAX_DECISIONS
      const kpi = { ...state.kpi }
      kpi.total += 1
      kpi.latencySum += latencyMs
      kpi.latencyCount += 1
      if (outcome.response?.duplicate) {
        kpi.duplicates += 1
      } else if (outcome.response) {
        switch (outcome.response.decision) {
          case 'approve':
            kpi.approved += 1
            break
          case 'review':
            kpi.review += 1
            kpi.flagged += 1
            break
          case 'decline':
            kpi.declined += 1
            kpi.flagged += 1
            break
        }
      } else {
        kpi.duplicates += 1
      }
      return { decisions, kpi }
    })
  },

  setFeedback: async (transactionId, label) => {
    // Optimistic local update
    set((state) => ({
      decisions: state.decisions.map((row) =>
        row.tx.transaction_id === transactionId && row.outcome.response ? { ...row, feedback: label } : row,
      ),
    }))
    const { baseUrl, apiKey } = get()
    try {
      await sendFeedback(baseUrl, apiKey, {
        transaction_id: transactionId,
        label,
        observed_at: new Date().toISOString(),
      })
      return true
    } catch {
      // Roll back so the UI never shows a label the backend rejected or lost.
      set((state) => ({
        decisions: state.decisions.map((row) =>
          row.tx.transaction_id === transactionId && row.outcome.response && row.feedback === label
            ? { ...row, feedback: undefined }
            : row,
        ),
      }))
      return false
    }
  },

  clearFeed: () => {
    buckets.length = 0
    lastBucketTime = -1
    set({
      decisions: [],
      kpi: { total: 0, approved: 0, review: 0, declined: 0, flagged: 0, duplicates: 0, latencySum: 0, latencyCount: 0 },
    })
  },
}))

/** Score one transaction through the current mode; always records the outcome. */
export async function dispatchScore(tx: TransactionEvent): Promise<DecisionRow | null> {
  const { mode, baseUrl, apiKey, recordDecision } = useStore.getState()
  const started = performance.now()
  if (mode === 'sim') {
    const response = scoreLocal(tx)
    const outcome: ScoreOutcome = response ? { response, source: 'sim' } : { response: null, source: 'sim' }
    recordDecision(tx, outcome, performance.now() - started)
    return useStore.getState().decisions[0] ?? null
  }
  try {
    const response: ScoreResponse = await scoreTransaction(baseUrl, apiKey, tx)
    const outcome: ScoreOutcome = { response, source: 'api' }
    recordDecision(tx, outcome, performance.now() - started)
    return useStore.getState().decisions[0] ?? null
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    recordDecision(tx, { response: null, source: 'error', error: message }, performance.now() - started)
    return useStore.getState().decisions[0] ?? null
  }
}
