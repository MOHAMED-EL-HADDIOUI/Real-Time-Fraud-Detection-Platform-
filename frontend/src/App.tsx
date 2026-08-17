import { lazy, Suspense, useState } from 'react'
import { Toaster } from 'sonner'
import { Header } from './components/Header'
import { ScoreConsole } from './components/ScoreConsole'
import { ConnectionPanel } from './components/ConnectionPanel'
import { Swap } from './ui'
import { useStore } from './store'

// Dashboard pulls in recharts — keep it out of the initial chunk
const Dashboard = lazy(() => import('./components/Dashboard').then((m) => ({ default: m.Dashboard })))

export default function App() {
  const view = useStore((s) => s.view)
  const [connOpen, setConnOpen] = useState(false)

  return (
    <div className="flex min-h-full flex-col">
      <Header onOpenConn={() => setConnOpen(true)} />
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-6">
        <Swap id={view}>
          {view === 'score' ? (
            <ScoreConsole />
          ) : (
            <Suspense fallback={<p className="py-24 text-center text-sm text-ink-faint">Loading dashboard…</p>}>
              <Dashboard />
            </Suspense>
          )}
        </Swap>
      </main>
      <footer className="border-t border-edge">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3 text-[11px] text-ink-faint">
          <span>Fraud Detection Platform — local console</span>
          <span>contracts: TransactionEvent v1.0 · decisions: approve / review / decline</span>
        </div>
      </footer>

      <Toaster
        theme="dark"
        position="bottom-right"
        toastOptions={{
          style: {
            background: 'var(--color-panel-2)',
            border: '1px solid var(--color-edge-strong)',
            color: 'var(--color-ink)',
            fontSize: '13px',
          },
        }}
      />
      <ConnectionPanel open={connOpen} onClose={() => setConnOpen(false)} />
    </div>
  )
}
