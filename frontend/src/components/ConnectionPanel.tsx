import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useStore } from '../store'
import { toast } from 'sonner'

export function ConnectionPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const baseUrl = useStore((s) => s.baseUrl)
  const apiKey = useStore((s) => s.apiKey)
  const setBaseUrl = useStore((s) => s.setBaseUrl)
  const setApiKey = useStore((s) => s.setApiKey)
  const [url, setUrl] = useState(baseUrl)
  const [key, setKey] = useState(apiKey)

  const save = () => {
    const trimmed = url.trim().replace(/\/+$/, '') || 'http://localhost:8080'
    setBaseUrl(trimmed)
    setApiKey(key)
    toast.success('Connection settings saved', { description: trimmed })
    onClose()
  }

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            className="fixed inset-0 z-50 bg-black/50"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={onClose}
          />
          {/* Modals are not anchored to a trigger — transform-origin stays centered */}
          <motion.div
            role="dialog"
            aria-modal="true"
            className="card fixed top-1/2 left-1/2 z-50 w-[26rem] max-w-[calc(100vw-2rem)] p-5"
            style={{ x: '-50%', y: '-50%' }}
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.97 }}
            transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
          >
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Connection</h2>
              <button onClick={onClose} className="btn-ghost size-7 p-0" aria-label="Close">
                ✕
              </button>
            </div>

            <div className="space-y-4">
              <div>
                <label className="label" htmlFor="base-url">API base URL</label>
                <input
                  id="base-url"
                  className="field font-mono text-xs"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="http://localhost:8080"
                  spellCheck={false}
                />
              </div>
              <div>
                <label className="label" htmlFor="api-key">
                  API key <span className="normal-case text-ink-faint">(FRAUD_API_KEY)</span>
                </label>
                <input
                  id="api-key"
                  className="field font-mono text-xs"
                  type="password"
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                  placeholder="leave empty if the backend has none set"
                  spellCheck={false}
                />
                <p className="mt-1.5 text-[11px] leading-relaxed text-ink-faint">
                  The backend requires a key whenever FRAUD_API_KEY is set in its environment — requests without a
                  matching key get 401.
                </p>
              </div>

              <div className="flex justify-end gap-2 pt-1">
                <button className="btn-ghost" onClick={onClose}>Cancel</button>
                <button className="btn-primary" onClick={save}>Save</button>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
