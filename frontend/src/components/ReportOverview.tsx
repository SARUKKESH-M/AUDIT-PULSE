import { CheckCircle2, Info } from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { Dashboard, RunHistoryItem } from '../types'
import { Badge, Card, Skeleton, StatusPill } from './ui'

interface ReportOverviewProps {
  dashboard: Dashboard | null
  runs: RunHistoryItem[]
  selectedRun: RunHistoryItem | null
  loading?: boolean
}

function formatRunDate(iso: string): string {
  const ms = parseUtcTimestampMs(iso)
  if (Number.isNaN(ms)) return iso
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(ms))
}

export default function ReportOverview({
  dashboard,
  runs,
  selectedRun,
  loading = false,
}: ReportOverviewProps) {
  if (loading && !dashboard) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {Array.from({ length: 8 }).map((_, idx) => (
          <Skeleton key={idx} className="h-24 w-full" />
        ))}
      </div>
    )
  }

  const totalRuns = dashboard?.summary.total_runs ?? runs.length

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Total Audit Runs
          </span>
          <p
            data-testid="report-overview-total-runs"
            className="font-display text-2xl font-bold text-obsidian tabular-nums"
          >
            {totalRuns}
          </p>
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Selected Audit Run
          </span>
          <p className="font-mono text-sm font-bold text-obsidian truncate pt-1">
            {selectedRun ? selectedRun.run_id : 'None'}
          </p>
          {selectedRun && (
            <p className="font-mono text-[11px] text-obsidian/55 truncate">
              {formatRunDate(selectedRun.collected_at)}
            </p>
          )}
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Selected Framework
          </span>
          <div className="pt-1">
            {selectedRun ? (
              <Badge variant="accent" className="font-mono">
                {selectedRun.framework_code}
              </Badge>
            ) : (
              <span className="text-sm text-obsidian/50">—</span>
            )}
          </div>
          <p className="text-[11px] text-obsidian/55">
            Fixed by selected audit run
          </p>
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Export Availability
          </span>
          <div className="pt-1">
            <StatusPill
              status={selectedRun ? 'pass' : 'pending'}
              label={selectedRun ? 'READY TO EXPORT' : 'NO RUN DATA'}
            />
          </div>
          <p className="text-[11px] text-obsidian/55">
            CSV &amp; PDF endpoints
          </p>
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Run Compliance
          </span>
          <p
            data-testid="report-overview-compliance"
            className="font-display text-2xl font-bold text-deepgreen tabular-nums"
          >
            {selectedRun ? `${selectedRun.compliance_pct.toFixed(1)}%` : '—'}
          </p>
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Passed Checks
          </span>
          <p className="font-display text-2xl font-bold text-deepgreen tabular-nums">
            {selectedRun ? selectedRun.passed : 0}
          </p>
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Failed / Errored
          </span>
          <p className="font-display text-2xl font-bold text-obsidian tabular-nums">
            {selectedRun ? selectedRun.failed + selectedRun.errors : 0}
          </p>
        </Card>

        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Pending Approvals
          </span>
          <p className="font-display text-2xl font-bold text-obsidian tabular-nums">
            {selectedRun ? selectedRun.pending_approvals : 0}
          </p>
        </Card>
      </div>

      <div className="rounded-lg bg-pearl border border-obsidian/12 px-4 py-3 flex items-start gap-3">
        {selectedRun ? (
          <CheckCircle2 className="w-4 h-4 text-deepgreen shrink-0 mt-0.5" />
        ) : (
          <Info className="w-4 h-4 text-accent shrink-0 mt-0.5" />
        )}
        <p className="text-xs text-obsidian/75 leading-relaxed">
          Live metrics above come from <code className="font-mono">GET /dashboard</code>{' '}
          for context. Downloaded CSV and PDF files are freshly generated
          server-side for the selected <code className="font-mono">run_id</code>{' '}
          via <code className="font-mono">GET /reports/audit.csv</code> and{' '}
          <code className="font-mono">GET /reports/audit.pdf</code>.
        </p>
      </div>
    </div>
  )
}
