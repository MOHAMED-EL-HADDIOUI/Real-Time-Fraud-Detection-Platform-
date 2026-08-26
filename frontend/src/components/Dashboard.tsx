import { useMemo } from 'react'
import type { ReactNode } from 'react'
import NumberFlow from '@number-flow/react'
import { motion } from 'motion/react'
import { toast } from 'sonner'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { buckets, useStore } from '../store'
import type { DecisionRow } from '../store'
import { decisionBadge, EmptyState, outcomeBadgeKind, sourceDot } from '../ui'
import { StatLabel } from '../ui'
import { clsx } from 'clsx'

const APPROVE = 'var(--color-approve)'
const REVIEW = 'var(--color-review)'
const DECLINE = 'var(--color-decline)'
const MUTED = 'var(--color-ink-faint)'
const GRID = 'var(--color-edge)'

function tooltipStyle() {
  return {
    contentStyle: {
      background: 'var(--color-panel-2)',
      border: '1px solid var(--color-edge-strong)',
      borderRadius: 10,
      fontSize: 12,
      color: 'var(--color-ink)',
    },
    labelStyle: { color: 'var(--color-ink-dim)', fontSize: 11 },
  }
}

function KpiTile({ label, value, accent }: { label: string; value: number; accent?: string }) {
  return (
    <div className="card px-4 py-3.5">
      <StatLabel>{label}</StatLabel>
      <NumberFlow
        value={value}
        className="mt-1 block text-2xl font-semibold tabular-nums"
        style={accent ? { color: accent } : undefined}
      />
    </div>
  )
}

function VolumeChart() {
  const decisions = useStore((s) => s.decisions)
  // Re-render trigger: decisions change. Buckets are a module-level mutable array.
  const data = useMemo(
    () =>
      buckets.map((b) => ({
        ...b,
        time: new Date(b.t).toLocaleTimeString([], { minute: '2-digit', second: '2-digit' }),
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [decisions],
  )
  return (
    <ResponsiveContainer width="100%" height={190}>
      <AreaChart data={data} margin={{ top: 8, right: 4, left: -22, bottom: 0 }}>
        <defs>
          <linearGradient id="totalFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={0.25} />
            <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="flaggedFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={DECLINE} stopOpacity={0.3} />
            <stop offset="100%" stopColor={DECLINE} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="time" tick={{ fill: MUTED, fontSize: 10 }} tickLine={false} axisLine={false} minTickGap={40} />
        <YAxis tick={{ fill: MUTED, fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} width={46} />
        <Tooltip {...tooltipStyle()} />
        <Area type="monotone" dataKey="total" name="Transactions" stroke="var(--color-accent)" strokeWidth={1.5} fill="url(#totalFill)" isAnimationActive={false} />
        <Area type="monotone" dataKey="flagged" name="Flagged" stroke={DECLINE} strokeWidth={1.5} fill="url(#flaggedFill)" isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

function DecisionMixChart() {
  const kpi = useStore((s) => s.kpi)
  const data = [
    { name: 'Approve', value: kpi.approved, color: APPROVE },
    { name: 'Review', value: kpi.review, color: REVIEW },
    { name: 'Decline', value: kpi.declined, color: DECLINE },
  ].filter((d) => d.value > 0)
  if (data.length === 0) return <EmptyState title="No decisions yet" hint="Score transactions to populate the mix." />
  return (
    <div className="flex items-center gap-4">
      <ResponsiveContainer width="55%" height={160}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius={44} outerRadius={68} paddingAngle={3} strokeWidth={0} isAnimationActive={false}>
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.color} />
            ))}
          </Pie>
          <Tooltip {...tooltipStyle()} />
        </PieChart>
      </ResponsiveContainer>
      <ul className="space-y-2">
        {data.map((d) => (
          <li key={d.name} className="flex items-center gap-2 text-xs">
            <span className="size-2 rounded-sm" style={{ background: d.color }} />
            <span className="text-ink-dim">{d.name}</span>
            <span className="font-mono text-ink tabular-nums">{d.value}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function ScoreHistogramChart() {
  const decisions = useStore((s) => s.decisions)
  const data = useMemo(() => {
    const bins = Array.from({ length: 10 }, (_, i) => ({
      range: `${i * 10}`,
      count: 0,
    }))
    for (const row of decisions) {
      if (!row.outcome.response) continue
      const idx = Math.min(9, Math.floor(row.outcome.response.fraud_score * 10))
      bins[idx].count += 1
    }
    return bins
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [decisions])
  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={data} margin={{ top: 8, right: 4, left: -22, bottom: 0 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="range" tick={{ fill: MUTED, fontSize: 10 }} tickLine={false} axisLine={false} />
        <YAxis tick={{ fill: MUTED, fontSize: 10 }} tickLine={false} axisLine={false} allowDecimals={false} width={46} />
        <Tooltip {...tooltipStyle()} cursor={{ fill: 'rgba(255,255,255,0.04)' }} />
        <Bar dataKey="count" name="Decisions" radius={[3, 3, 0, 0]} isAnimationActive={false}>
          {data.map((entry, i) => (
            <Cell key={entry.range} fill={i >= 7 ? DECLINE : i >= 4 ? REVIEW : APPROVE} fillOpacity={0.75} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

function FeedRow({ row }: { row: DecisionRow }) {
  const kind = outcomeBadgeKind(row.outcome)
  const setFeedback = useStore((s) => s.setFeedback)
  const tx = row.tx
  const label = async (value: 0 | 1) => {
    // The optimistic label is rolled back by the store when the write fails.
    const ok = await setFeedback(tx.transaction_id, value)
    if (!ok) toast.error('Feedback not saved', { description: `The backend rejected the label for ${tx.transaction_id}.` })
  }
  return (
    <motion.tr
      layout
      initial={{ opacity: 0, y: -6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25, ease: [0.23, 1, 0.32, 1] }}
      className="border-b border-edge/60 text-xs last:border-0"
    >
      <td className="px-4 py-2.5 font-mono text-ink-dim">{tx.transaction_id}</td>
      <td className="px-4 py-2.5 tabular-nums text-ink">
        {tx.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })} <span className="text-ink-faint">{tx.currency}</span>
      </td>
      <td className="px-4 py-2.5 text-ink-dim">{tx.country}</td>
      <td className="px-4 py-2.5 text-ink-dim">{tx.channel}</td>
      <td className="px-4 py-2.5">
        <span className={decisionBadge({ kind })}>
          {kind === 'dup' ? 'duplicate' : kind === 'error' ? 'error' : row.outcome.response?.decision}
        </span>
      </td>
      <td className="px-4 py-2.5 font-mono tabular-nums text-ink-dim">
        {row.outcome.response ? (row.outcome.response.fraud_score * 100).toFixed(1) : '—'}
      </td>
      <td className="px-4 py-2.5 font-mono tabular-nums text-ink-faint">{row.latency_ms.toFixed(0)}ms</td>
      <td className="px-4 py-2.5">
        <span className="flex items-center gap-1.5">
          <span className={clsx('size-1.5 rounded-full', sourceDot[row.outcome.source])} title={row.outcome.source} />
          {row.outcome.response && !row.outcome.response.duplicate && (
            <span className="flex gap-1">
              <FeedbackBtn active={row.feedback === 1} onClick={() => void label(1)} label="Fraud">
                !
              </FeedbackBtn>
              <FeedbackBtn active={row.feedback === 0} onClick={() => void label(0)} label="Legit">
                ✓
              </FeedbackBtn>
            </span>
          )}
        </span>
      </td>
    </motion.tr>
  )
}

function FeedbackBtn({
  active,
  onClick,
  label,
  children,
}: {
  active: boolean
  onClick: () => void
  label: string
  children: ReactNode
}) {
  return (
    <button
      onClick={onClick}
      title={`Label as ${label.toLowerCase()}`}
      aria-label={`Label transaction as ${label.toLowerCase()}`}
      aria-pressed={active}
      className={clsx(
        'flex size-5 items-center justify-center rounded border text-[10px] font-bold transition-colors duration-150',
        active
          ? label === 'Fraud'
            ? 'border-decline/50 bg-decline/20 text-decline'
            : 'border-approve/50 bg-approve/20 text-approve'
          : 'border-edge text-ink-faint hover:border-edge-strong hover:text-ink-dim',
      )}
    >
      {children}
    </button>
  )
}

export function Dashboard() {
  const kpi = useStore((s) => s.kpi)
  const decisions = useStore((s) => s.decisions)
  const clearFeed = useStore((s) => s.clearFeed)
  const avgLatency = kpi.latencyCount > 0 ? kpi.latencySum / kpi.latencyCount : 0
  const flaggedRate = kpi.total > 0 ? kpi.flagged / kpi.total : 0

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <KpiTile label="Scored" value={kpi.total} />
        <KpiTile label="Approved" value={kpi.approved} accent={APPROVE} />
        <KpiTile label="Review" value={kpi.review} accent={REVIEW} />
        <KpiTile label="Declined" value={kpi.declined} accent={DECLINE} />
        <KpiTile label="Duplicates" value={kpi.duplicates} />
        <div className="card px-4 py-3.5">
          <StatLabel>Avg latency</StatLabel>
          <NumberFlow
            value={Math.round(avgLatency * 10) / 10}
            suffix="ms"
            format={{ maximumFractionDigits: 1 }}
            className="mt-1 block text-2xl font-semibold tabular-nums"
          />
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
        <div className="card p-5">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold">Decision volume</h3>
              <p className="text-xs text-ink-faint">30-second buckets · last 12 minutes</p>
            </div>
            <div className="flex items-center gap-3 text-[11px] text-ink-faint">
              <span className="flex items-center gap-1.5">
                <span className="h-0.5 w-4 rounded bg-accent" /> total
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-0.5 w-4 rounded" style={{ background: DECLINE }} /> flagged
              </span>
            </div>
          </div>
          {kpi.total === 0 ? (
            <EmptyState title="No volume yet" hint="Decisions appear here in 30-second buckets as transactions are scored." />
          ) : (
            <VolumeChart />
          )}
        </div>

        <div className="grid gap-5">
          <div className="card p-5">
            <h3 className="mb-2 text-sm font-semibold">Decision mix</h3>
            <DecisionMixChart />
          </div>
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-[20rem_1fr]">
        <div className="card p-5">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Score distribution</h3>
            <span className="chip">{(flaggedRate * 100).toFixed(0)}% flagged</span>
          </div>
          {kpi.total === 0 ? (
            <EmptyState title="No scores yet" hint="Histogram of fraud scores across all decisions." />
          ) : (
            <ScoreHistogramChart />
          )}
        </div>

        <div className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-edge px-4 py-3">
            <h3 className="text-sm font-semibold">
              Decision feed{' '}
              <span className="ml-1 font-normal text-ink-faint">
                {Math.min(60, decisions.length)} of {decisions.length}
              </span>
            </h3>
            <button className="btn-ghost px-2.5 py-1 text-xs" onClick={clearFeed} disabled={decisions.length === 0}>
              Clear
            </button>
          </div>
          {decisions.length === 0 ? (
            <EmptyState title="Feed is empty" hint="Every score, duplicate, and error lands here, newest first." />
          ) : (
            <div className="max-h-[26rem] overflow-auto">
              <table className="w-full border-collapse text-left">
                <caption className="sr-only">Recent scoring decisions, newest first, with analyst feedback controls</caption>
                <thead className="sticky top-0 z-10 bg-panel">
                  <tr className="border-b border-edge text-[10px] tracking-[0.08em] text-ink-faint uppercase">
                    <th scope="col" className="px-4 py-2 font-medium">Transaction</th>
                    <th scope="col" className="px-4 py-2 font-medium">Amount</th>
                    <th scope="col" className="px-4 py-2 font-medium">Ctry</th>
                    <th scope="col" className="px-4 py-2 font-medium">Ch.</th>
                    <th scope="col" className="px-4 py-2 font-medium">Decision</th>
                    <th scope="col" className="px-4 py-2 font-medium">Score</th>
                    <th scope="col" className="px-4 py-2 font-medium">Lat.</th>
                    <th scope="col" className="px-4 py-2 font-medium">Src · Label</th>
                  </tr>
                </thead>
                <tbody>
                  {decisions.slice(0, 60).map((row) => (
                    <FeedRow key={`${row.tx.transaction_id}-${row.ts}`} row={row} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
