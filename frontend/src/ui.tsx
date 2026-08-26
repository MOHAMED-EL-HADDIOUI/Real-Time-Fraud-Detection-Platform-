import { clsx } from 'clsx'
import { cva } from 'class-variance-authority'
import type { DecisionKind, ScoreSource } from './lib/api'
import { AnimatePresence, motion } from 'motion/react'
import type { ReactNode } from 'react'

export const decisionBadge = cva(
  'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-wide uppercase',
  {
    variants: {
      kind: {
        approve: 'border-approve/30 bg-approve/10 text-approve',
        review: 'border-review/30 bg-review/10 text-review',
        decline: 'border-decline/30 bg-decline/10 text-decline',
        dup: 'border-edge bg-panel-2 text-ink-faint',
        error: 'border-decline/30 bg-decline/10 text-decline',
      },
    },
    defaultVariants: { kind: 'dup' },
  },
)

export const sourceDot: Record<ScoreSource, string> = {
  api: 'bg-accent',
  sim: 'bg-review',
  error: 'bg-decline',
}

const decisionColors: Record<DecisionKind, string> = {
  approve: 'var(--color-approve)',
  review: 'var(--color-review)',
  decline: 'var(--color-decline)',
}

export function outcomeBadgeKind(outcome: { response: { decision: DecisionKind; duplicate?: boolean } | null; source: ScoreSource }): 'approve' | 'review' | 'decline' | 'dup' | 'error' {
  if (outcome.source === 'error') return 'error'
  if (!outcome.response || outcome.response.duplicate) return 'dup'
  return outcome.response.decision
}

export function ScoreBar({ score, decision }: { score: number; decision: DecisionKind }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="relative h-1.5 w-24 overflow-hidden rounded-full bg-panel-2">
        <motion.div
          className="absolute inset-y-0 left-0 rounded-full"
          style={{ backgroundColor: decisionColors[decision] }}
          initial={{ width: 0 }}
          animate={{ width: `${Math.round(score * 100)}%` }}
          transition={{ duration: 0.5, ease: [0.23, 1, 0.32, 1] }}
        />
      </div>
      <span className="font-mono text-xs text-ink-dim tabular-nums">{(score * 100).toFixed(1)}</span>
    </div>
  )
}

export function EmptyState({ title, hint }: { title: string; hint: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-1.5 px-6 py-14 text-center">
      <div className="size-9 rounded-lg border border-edge bg-panel-2" />
      <p className="text-sm font-medium text-ink-dim">{title}</p>
      <p className="max-w-60 text-xs text-ink-faint">{hint}</p>
    </div>
  )
}

/** Swap wrapper: crossfade between keyed children (mount-only, never on unmount). */
export function Swap({ id, children, className }: { id: string; children: ReactNode; className?: string }) {
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={id}
        initial={{ opacity: 0, y: 8, scale: 0.985 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}
        className={className}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  )
}

export function StatLabel({ children }: { children: ReactNode }) {
  return (
    <span className={clsx('text-[11px] font-medium tracking-[0.08em] uppercase text-ink-faint')}>{children}</span>
  )
}
