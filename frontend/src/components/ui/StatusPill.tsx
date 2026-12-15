import type { ReactNode } from 'react'
import { AlertCircle, CheckCircle2, Clock, ShieldAlert, ShieldCheck, XCircle } from 'lucide-react'

export type StatusKind =
  | 'pass'
  | 'fail'
  | 'error'
  | 'pending'
  | 'verified'
  | 'tampered'
  | 'active'
  | 'planned'

export interface StatusPillProps {
  status: StatusKind
  label?: string
  icon?: ReactNode
  className?: string
}

const STATUS_STYLES: Record<
  StatusKind,
  { classes: string; defaultLabel: string; defaultIcon: ReactNode }
> = {
  pass: {
    classes: 'bg-deepgreen/12 text-deepgreen border border-deepgreen/25',
    defaultLabel: 'PASS',
    defaultIcon: <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />,
  },
  verified: {
    classes: 'bg-deepgreen/12 text-deepgreen border border-deepgreen/25',
    defaultLabel: 'VERIFIED',
    defaultIcon: <ShieldCheck className="w-3.5 h-3.5 shrink-0" />,
  },
  fail: {
    classes: 'bg-obsidian text-surface border border-obsidian',
    defaultLabel: 'FAIL',
    defaultIcon: <XCircle className="w-3.5 h-3.5 shrink-0" />,
  },
  tampered: {
    classes: 'bg-obsidian text-cream border border-obsidian',
    defaultLabel: 'TAMPER DETECTED',
    defaultIcon: <ShieldAlert className="w-3.5 h-3.5 shrink-0" />,
  },
  error: {
    classes: 'bg-cream text-obsidian border border-obsidian/30',
    defaultLabel: 'ERROR',
    defaultIcon: <AlertCircle className="w-3.5 h-3.5 shrink-0" />,
  },
  pending: {
    classes: 'bg-cream/85 text-obsidian border border-obsidian/20',
    defaultLabel: 'PENDING',
    defaultIcon: <Clock className="w-3.5 h-3.5 shrink-0" />,
  },
  active: {
    classes: 'bg-accent/15 text-obsidian border border-accent/40',
    defaultLabel: 'ACTIVE',
    defaultIcon: <span className="w-1.5 h-1.5 rounded-full bg-accent" />,
  },
  planned: {
    classes: 'bg-obsidian/8 text-obsidian/70 border border-obsidian/15',
    defaultLabel: 'PHASE UI-03+',
    defaultIcon: <span className="w-1.5 h-1.5 rounded-full bg-obsidian/45" />,
  },
}

export default function StatusPill({
  status,
  label,
  icon,
  className = '',
}: StatusPillProps) {
  const spec = STATUS_STYLES[status]
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold tracking-wide ${spec.classes} ${className}`}
    >
      {icon ?? spec.defaultIcon}
      <span>{label ?? spec.defaultLabel}</span>
    </span>
  )
}
