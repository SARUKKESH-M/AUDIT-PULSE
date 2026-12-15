import { Clock, Play, RefreshCw } from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { Dashboard } from '../types'
import { Button, StatusPill } from './ui'

interface OverviewHeaderProps {
  dashboard: Dashboard | null
  lastRefreshedAt: Date | null
  loading: boolean
  onRefresh: () => void
  onRunAudit: () => void
}

function formatDateTime(value: Date | string): string {
  const date =
    typeof value === 'string' ? new Date(parseUtcTimestampMs(value)) : value
  if (Number.isNaN(date.getTime())) {
    return typeof value === 'string' ? value : ''
  }
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export default function OverviewHeader({
  dashboard,
  lastRefreshedAt,
  loading,
  onRefresh,
  onRunAudit,
}: OverviewHeaderProps) {
  const isColdStart = dashboard?.status === 'cold_start'
  const lastCollectionIso = dashboard?.most_recent_run?.collected_at ?? null

  return (
    <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
      <div className="space-y-1.5 min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
            Compliance Overview
          </h2>
          {dashboard && (
            <StatusPill
              status={isColdStart ? 'pending' : 'verified'}
              label={isColdStart ? 'COLD START' : 'MONITORING ACTIVE'}
            />
          )}
        </div>
        <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
          {isColdStart
            ? 'No compliance runs have been recorded yet. Launch an initial repository collection to establish your posture baseline.'
            : 'Real-time governance posture across automated repository checks, risk scoring, human sign-offs, and ledger integrity.'}
        </p>

        {(lastCollectionIso || lastRefreshedAt) && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 pt-1 text-xs text-obsidian/60">
            {lastCollectionIso && (
              <span className="inline-flex items-center gap-1.5 font-mono">
                <Clock className="w-3.5 h-3.5 text-accent" />
                Latest run: {formatDateTime(lastCollectionIso)}
              </span>
            )}
            {lastRefreshedAt && (
              <span className="inline-flex items-center gap-1.5 font-mono">
                Last synced: {formatDateTime(lastRefreshedAt)}
              </span>
            )}
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2.5 shrink-0">
        <Button
          variant="outline"
          size="md"
          onClick={onRefresh}
          disabled={loading}
          leftIcon={
            <RefreshCw
              className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`}
            />
          }
        >
          {loading ? 'Syncing...' : 'Sync Posture'}
        </Button>

        <Button
          variant="primary"
          size="md"
          onClick={onRunAudit}
          leftIcon={<Play className="w-3.5 h-3.5" />}
        >
          Run Audit
        </Button>
      </div>
    </section>
  )
}
