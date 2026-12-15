import { CheckCircle2, Info, ShieldAlert, X } from 'lucide-react'
import { FOCUS_RING } from '../../styles/tokens'

export type ToastTone = 'success' | 'info' | 'warning' | 'error'

export interface ToastProps {
  tone?: ToastTone
  title: string
  message?: string
  onDismiss?: () => void
}

const TOAST_CLASSES: Record<ToastTone, string> = {
  success: 'bg-deepgreen text-surface border border-deepgreen',
  info: 'bg-obsidian text-surface border border-accent/60',
  warning: 'bg-cream text-obsidian border border-obsidian/25',
  error: 'bg-obsidian text-surface border border-obsidian',
}

export default function Toast({
  tone = 'info',
  title,
  message,
  onDismiss,
}: ToastProps) {
  const icon =
    tone === 'success' ? (
      <CheckCircle2 className="w-4 h-4 shrink-0" />
    ) : tone === 'info' ? (
      <Info className="w-4 h-4 text-accent shrink-0" />
    ) : (
      <ShieldAlert className="w-4 h-4 shrink-0" />
    )

  return (
    <div
      role="status"
      aria-live="polite"
      className={`rounded-lg px-4 py-3 shadow-elevated flex items-start justify-between gap-3 ${TOAST_CLASSES[tone]}`}
    >
      <div className="flex items-start gap-2.5 text-xs sm:text-sm">
        <span className="mt-0.5">{icon}</span>
        <div>
          <p className="font-semibold">{title}</p>
          {message && <p className="opacity-85 text-xs mt-0.5">{message}</p>}
        </div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss notification"
          className={`p-1 rounded hover:opacity-80 ${FOCUS_RING}`}
        >
          <X className="w-3.5 h-3.5" />
        </button>
      )}
    </div>
  )
}
