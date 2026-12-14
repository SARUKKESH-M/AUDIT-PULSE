import { useEffect, useState } from 'react'
import { KeyRound, Loader2, ShieldCheck, XCircle } from 'lucide-react'
import { UnauthorizedError } from '../api'

interface DemoAccessScreenProps {
  onUnlock: (key: string) => Promise<void>
  initialError?: string | null
}

export default function DemoAccessScreen({
  onUnlock,
  initialError = null,
}: DemoAccessScreenProps) {
  const [keyInput, setKeyInput] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(initialError)

  useEffect(() => {
    setError(initialError)
  }, [initialError])

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = keyInput.trim()
    if (!trimmed) {
      setError('Please enter the demo access key.')
      return
    }

    setSubmitting(true)
    setError(null)
    try {
      await onUnlock(trimmed)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        setError('Invalid demo access key. Please verify the key and try again.')
      } else {
        setError(
          err instanceof Error
            ? err.message
            : 'Unable to verify demo access key.'
        )
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-cream text-navy flex items-center justify-center px-6 py-12">
      <div className="w-full max-w-md bg-paper rounded-lg shadow-sm border border-edge p-8 space-y-6">
        <div className="flex items-center gap-3">
          <ShieldCheck className="w-8 h-8 text-amber shrink-0" />
          <div>
            <h1 className="text-2xl font-bold text-navy leading-tight">
              AuditPulse
            </h1>
            <p className="text-sm text-muted">
              Protected Hackathon Demo Access
            </p>
          </div>
        </div>

        <p className="text-sm text-muted leading-relaxed">
          Enter the shared demo access key to unlock the dashboard. Keys are
          kept in <code className="text-navy font-semibold">sessionStorage</code>{' '}
          for this browser tab only and cleared when you log out.
        </p>

        {error && (
          <div
            role="alert"
            className="bg-fail text-white px-4 py-3 rounded-lg text-sm font-medium flex items-center gap-2"
          >
            <XCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <div>
            <label
              htmlFor="demo-access-key"
              className="block text-xs font-semibold uppercase tracking-wide text-muted mb-1.5"
            >
              Demo Access Key
            </label>
            <div className="relative">
              <KeyRound className="w-4 h-4 text-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                id="demo-access-key"
                type="password"
                value={keyInput}
                onChange={(e) => setKeyInput(e.target.value)}
                placeholder="Enter demo access key"
                autoComplete="off"
                className="w-full pl-9 pr-3 py-2 rounded border border-edge bg-cream text-navy text-sm focus:outline-none focus:border-amber"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded bg-amber text-white text-sm font-semibold hover:bg-amber/90 disabled:opacity-50"
          >
            {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
            {submitting ? 'Verifying...' : 'Unlock Demo'}
          </button>
        </form>

        <p className="text-xs text-muted border-t border-edge pt-4">
          Controlled demo environment only — do not upload confidential data.
        </p>
      </div>
    </div>
  )
}
