import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { useStore } from '../store'
import { toast } from 'sonner'

const FOCUSABLE = 'button, input, select, textarea, a[href], [tabindex]:not([tabindex="-1"])'

export function ConnectionPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const baseUrl = useStore((s) => s.baseUrl)
  const apiKey = useStore((s) => s.apiKey)
  const setBaseUrl = useStore((s) => s.setBaseUrl)
  const setApiKey = useStore((s) => s.setApiKey)
  const [url, setUrl] = useState(baseUrl)
  const [key, setKey] = useState(apiKey)
  const dialogRef = useRef<HTMLDivElement | null>(null)
  const urlRef = useRef<HTMLInputElement | null>(null)

  // Focus management: move focus into the dialog on open, trap Tab inside it,
  // close on Escape, and restore focus to the trigger on dismiss.
  useEffect(() => {
    if (!open) return
    const opener = document.activeElement as HTMLElement | null
    urlRef.current?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
        return
      }
      if (event.key !== 'Tab' || !dialogRef.current) return
      const focusable = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE))
      if (focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      const active = document.activeElement
      if (event.shiftKey && (active === first || !dialogRef.current.contains(active))) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && active === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      opener?.focus()
    }
  }, [open, onClose])

  // Re-seed the draft fields each time the panel opens.
  useEffect(() => {
    if (open) {
      setUrl(baseUrl)
      setKey(apiKey)
    }
  }, [open, baseUrl, apiKey])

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
            aria-labelledby="connection-title"
            ref={dialogRef}
            className="card fixed top-1/2 left-1/2 z-50 w-[26rem] max-w-[calc(100vw-2rem)] p-5"
            style={{ x: '-50%', y: '-50%' }}
            initial={{ opacity: 0, scale: 0.96 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 0.97 }}
            transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
          >
            <div className="mb-4 flex items-center justify-between">
              <h2 id="connection-title" className="text-sm font-semibold">Connection</h2>
              <button onClick={onClose} className="btn-ghost size-7 p-0" aria-label="Close">
                ✕
              </button>
            </div>

            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault()
                save()
              }}
            >
              <div>
                <label className="label" htmlFor="base-url">API base URL</label>
                <input
                  id="base-url"
                  ref={urlRef}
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
                  autoComplete="off"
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
                <button type="button" className="btn-ghost" onClick={onClose}>Cancel</button>
                <button type="submit" className="btn-primary">Save</button>
              </div>
            </form>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
