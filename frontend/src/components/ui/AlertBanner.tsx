import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react'
import { FOCUS_RING } from '../../styles/tokens'

export type AlertTone = 'error' | 'warning' | 'info' | 'success'

export interface AlertBannerProps {
  tone?: AlertTone
  message: string
  onDismiss?: () => void
  className?: string
}

const ALERT_CLASSES: Record<AlertTone, string> = {
  error: 'bg-obsidian text-surface border border-obsidian',
  warning: 'bg-cream text-obsidian border border-obsidian/25',
  info: 'bg-surface text-obsidian border border-accent/40',
  success: 'bg-deepgreen text-surface border border-deepgreen',
}

export default function AlertBanner({
  tone = 'error',
  message,
  onDismiss,
  className = '',
}: AlertBannerProps) {
  const icon =
    tone === 'success' ? (
      <CheckCircle2 className="w-4 h-4 shrink-0" />
    ) : tone === 'info' ? (
      <Info className="w-4 h-4 text-accent shrink-0" />
    ) : (
      <AlertCircle className="w-4 h-4 shrink-0" />
    )

  return (
    <div
      role="alert"
      className={`rounded-lg px-4 py-3 text-sm font-medium flex items-center justify-between gap-4 shadow-card ${ALERT_CLASSES[tone]} ${className}`}
    >
      <div className="flex items-center gap-2.5 min-w-0">
        {icon}
        <span className="break-words">{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className={`inline-flex items-center gap-1 text-xs font-semibold underline hover:opacity-80 shrink-0 ${FOCUS_RING}`}
        >
          <X className="w-3.5 h-3.5" />
          Dismiss
        </button>
      )}
    </div>
  )
}
