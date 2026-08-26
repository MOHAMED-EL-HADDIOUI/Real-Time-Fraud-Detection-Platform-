import { useEffect } from 'react'
import { useStore } from '../store'
import { clsx } from 'clsx'
import { motion } from 'motion/react'

function ConnDot() {
  const conn = useStore((s) => s.conn)
  const color =
    conn === 'connected' ? 'bg-approve' : conn === 'checking' ? 'bg-review' : conn === 'offline' ? 'bg-decline' : 'bg-ink-faint'
  const label =
    conn === 'connected' ? 'Connected' : conn === 'checking' ? 'Checking…' : conn === 'offline' ? 'Offline' : 'Unknown'
  return (
    <button
      onClick={() => void useStore.getState().checkConn()}
      className="chip cursor-pointer transition-colors duration-150 hover:border-edge-strong hover:text-ink"
      title="Click to re-check the backend"
    >
      <span className="relative flex size-2">
        {conn === 'checking' && <span className={clsx('absolute inline-flex size-full animate-ping rounded-full opacity-60', color)} />}
        <span className={clsx('relative inline-flex size-2 rounded-full', color)} />
      </span>
      {label}
    </button>
  )
}

function ModeToggle() {
  const mode = useStore((s) => s.mode)
  const setMode = useStore((s) => s.setMode)
  const options = [
    { value: 'api', label: 'API' },
    { value: 'sim', label: 'Simulate' },
  ] as const
  return (
    <div className="flex items-center rounded-lg border border-edge bg-panel p-0.5">
      {options.map((opt) => {
        const active = mode === opt.value
        return (
          <button
            key={opt.value}
            onClick={() => setMode(opt.value)}
            className={clsx(
              'relative rounded-md px-3 py-1.5 text-xs font-medium transition-colors duration-150',
              active ? 'text-ink' : 'text-ink-faint hover:text-ink-dim',
            )}
          >
            {active && (
              <motion.span
                layoutId="mode-pill"
                className="absolute inset-0 rounded-md bg-panel-2 border border-edge-strong"
                transition={{ type: 'spring', duration: 0.35, bounce: 0.15 }}
              />
            )}
            <span className="relative">{opt.label}</span>
          </button>
        )
      })}
    </div>
  )
}

function ViewTabs() {
  const view = useStore((s) => s.view)
  const setView = useStore((s) => s.setView)
  const tabs = [
    { value: 'score', label: 'Score' },
    { value: 'dashboard', label: 'Dashboard' },
  ] as const
  return (
    <div className="flex items-center gap-1">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          onClick={() => setView(tab.value)}
          className={clsx(
            'rounded-lg px-3 py-1.5 text-sm font-medium transition-colors duration-150',
            view === tab.value ? 'bg-panel-2 text-ink' : 'text-ink-dim hover:bg-panel-2/60 hover:text-ink',
          )}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}

export function Header({ onOpenConn }: { onOpenConn: () => void }) {
  const mode = useStore((s) => s.mode)
  const baseUrl = useStore((s) => s.baseUrl)
  const health = useStore((s) => s.health)
  const streaming = useStore((s) => s.streaming)

  useEffect(() => {
    if (mode === 'api') void useStore.getState().checkConn()
  }, [mode, baseUrl])

  return (
    <header className="sticky top-0 z-40 border-b border-edge bg-bg/85 backdrop-blur-md">
      <div className="mx-auto flex min-h-14 max-w-6xl flex-wrap items-center gap-x-4 gap-y-1.5 px-5 py-2">
        <div className="flex items-center gap-2.5">
          <div className="flex size-7 items-center justify-center rounded-lg bg-accent/15 text-accent">
            <svg viewBox="0 0 20 20" fill="none" className="size-4">
              <path d="M10 2l6 2.5v4.2c0 3.9-2.6 6.6-6 8.3-3.4-1.7-6-4.4-6-8.3V4.5L10 2z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
              <path d="M7.6 9.8l1.7 1.7 3.1-3.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
          <span className="text-sm font-semibold tracking-tight">Fraud Detection</span>
        </div>

        <div className="mx-auto">
          <ViewTabs />
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2">
          {streaming && (
            <span className="chip" title="Stream simulator is running (Score view)">
              <span className="size-1.5 animate-pulse rounded-full bg-review" /> streaming
            </span>
          )}
          {mode === 'api' && health && (
            <span className="chip" title="Backend model version">
              <span className="text-ink-faint">model</span> {health.model_version}
            </span>
          )}
          <ConnDot />
          <ModeToggle />
          <button onClick={onOpenConn} className="btn-ghost px-2.5 py-1.5" title="Connection settings">
            <svg viewBox="0 0 20 20" fill="none" className="size-4">
              <path d="M10 12.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z" stroke="currentColor" strokeWidth="1.3" />
              <path d="M8.3 3.6l-.4 1.5a5 5 0 00-1.3.75L5.2 5.3 3.5 8.2l1.1 1.1a5 5 0 000 1.5l-1.1 1 1.7 2.9 1.4-.55a5 5 0 001.3.75l.4 1.5h3.4l.4-1.5a5 5 0 001.3-.75l1.4.55 1.7-2.9-1.1-1a5 5 0 000-1.5l1.1-1.1-1.7-2.9-1.4.55a5 5 0 00-1.3-.75l-.4-1.5H8.3z" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
            </svg>
          </button>
        </div>
      </div>
    </header>
  )
}
