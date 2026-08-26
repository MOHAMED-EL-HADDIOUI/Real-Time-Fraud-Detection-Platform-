// API contract mirrors src/fraud_platform/contracts/schemas.py exactly.

export type Channel = 'web' | 'mobile' | 'pos' | 'api'
export type DecisionKind = 'approve' | 'review' | 'decline'

export interface TransactionEvent {
  schema_version: '1.0'
  transaction_id: string
  customer_id: string
  event_time: string // ISO 8601 UTC
  amount: number
  currency: string
  country: string
  merchant_id: string
  channel: Channel
}

export interface ScoreResponse {
  transaction_id: string
  fraud_score: number
  decision: DecisionKind
  model_version: string
  latency_ms: number
  /** True when this transaction_id was already scored — the original decision is replayed. */
  duplicate?: boolean
}

export interface FeedbackEvent {
  transaction_id: string
  label: 0 | 1
  observed_at: string
}

export interface HealthResponse {
  status: string
  model_version: string
}

export type ScoreSource = 'api' | 'sim' | 'error'

export interface ScoreOutcome {
  response: ScoreResponse | null
  source: ScoreSource
  error?: string
}

export function scoreRequest(tx: TransactionEvent): { transaction: TransactionEvent } {
  return { transaction: tx }
}

export class ApiError extends Error {
  readonly status: number
  readonly kind: 'http' | 'network'

  constructor(message: string, status: number, kind: 'http' | 'network') {
    super(message)
    this.status = status
    this.kind = kind
  }
}

async function request<T>(path: string, init: RequestInit, baseUrl: string, apiKey: string): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: {
        'content-type': 'application/json',
        ...(apiKey ? { 'x-api-key': apiKey } : {}),
        ...(init.headers ?? {}),
      },
    })
  } catch {
    throw new ApiError(`Network error — cannot reach ${baseUrl}`, 0, 'network')
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = (await res.json()) as { detail?: string; message?: string }
      detail = body.detail ?? body.message ?? detail
    } catch {
      // non-JSON error body
    }
    throw new ApiError(detail, res.status, 'http')
  }
  return (await res.json()) as T
}

export function checkHealth(baseUrl: string): Promise<HealthResponse> {
  return request('/health', { method: 'GET' }, baseUrl, '')
}

export function scoreTransaction(
  baseUrl: string,
  apiKey: string,
  tx: TransactionEvent,
): Promise<ScoreResponse> {
  return request('/v1/score', { method: 'POST', body: JSON.stringify(scoreRequest(tx)) }, baseUrl, apiKey)
}

export function sendFeedback(baseUrl: string, apiKey: string, event: FeedbackEvent): Promise<unknown> {
  return request('/v1/feedback', { method: 'POST', body: JSON.stringify(event) }, baseUrl, apiKey)
}
