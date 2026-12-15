import { useEffect, useState } from 'react'
import { GitCompare } from 'lucide-react'
import { getDriftReport, parseUtcTimestampMs, UnauthorizedError } from '../api'
import type { DriftChange, DriftReport, RunHistoryItem } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  Select,
  StatusPill,
  type DataTableColumn,
} from './ui'

interface DriftPanelProps {
  runs: RunHistoryItem[]
  onUnauthorized: () => void
}

function formatRunOption(run: RunHistoryItem): string {
  const ms = parseUtcTimestampMs(run.collected_at)
  const formatted = Number.isNaN(ms)
    ? run.collected_at.slice(0, 16)
    : new Intl.DateTimeFormat(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      }).format(new Date(ms))
  return `${run.framework_code} · ${formatted} (${run.passed}/${run.total})`
}

function directionBadgeVariant(
  direction: string
): 'success' | 'obsidian' | 'neutral' {
  if (direction === 'improvement') return 'success'
  if (direction === 'regression') return 'obsidian'
  return 'neutral'
}

export default function DriftPanel({ runs, onUnauthorized }: DriftPanelProps) {
  const [runA, setRunA] = useState<string>(() => runs[1]?.run_id ?? '')
  const [runB, setRunB] = useState<string>(() => runs[0]?.run_id ?? '')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [report, setReport] = useState<DriftReport | null>(null)

  useEffect(() => {
    if (runs.length >= 2) {
      setRunA((prev) =>
        prev && runs.some((r) => r.run_id === prev) ? prev : runs[1].run_id
      )
      setRunB((prev) =>
        prev && runs.some((r) => r.run_id === prev) ? prev : runs[0].run_id
      )
    } else {
      setRunA('')
      setRunB('')
      setReport(null)
    }
  }, [runs])

  async function handleCompare() {
    if (!runA || !runB) return
    setLoading(true)
    setError(null)
    try {
      const data = await getDriftReport(runA, runB)
      setReport(data)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorized()
        return
      }
      setReport(null)
      setError(
        err instanceof Error ? err.message : 'Unable to compute drift report.'
      )
    } finally {
      setLoading(false)
    }
  }

  const columns: Array<DataTableColumn<DriftChange>> = [
    {
      key: 'code',
      header: 'Control',
      render: (item) => (
        <span className="font-mono text-xs font-bold text-obsidian">
          {item.control_code}
        </span>
      ),
    },
    {
      key: 'title',
      header: 'Control Name',
      render: (item) => (
        <span className="text-xs sm:text-sm text-obsidian">
          {item.control_title}
        </span>
      ),
    },
    {
      key: 'transition',
      header: 'Transition',
      render: (item) => (
        <span className="font-mono text-xs text-obsidian/80 whitespace-nowrap">
          {item.status_a ? item.status_a.toUpperCase() : 'NONE'} →{' '}
          {item.status_b ? item.status_b.toUpperCase() : 'NONE'}
        </span>
      ),
    },
    {
      key: 'change_type',
      header: 'Change',
      render: (item) => (
        <Badge variant="neutral" className="capitalize">
          {item.change_type.replace('_', ' ')}
        </Badge>
      ),
    },
    {
      key: 'direction',
      header: 'Direction',
      align: 'right',
      render: (item) => (
        <Badge
          variant={directionBadgeVariant(item.direction)}
          className="capitalize"
        >
          {item.direction}
        </Badge>
      ),
    },
  ]

  const options = runs.map((r) => ({
    value: r.run_id,
    label: formatRunOption(r),
  }))

  return (
    <Card>
      <CardHeader
        title="Compliance Drift Comparison"
        subtitle="Compare two evaluation runs to detect improvements, regressions, or added controls."
        icon={<GitCompare className="w-4 h-4" />}
        action={
          report && (
            <StatusPill
              status={report.drift_detected ? 'pending' : 'verified'}
              label={report.drift_detected ? 'DRIFT DETECTED' : 'NO DRIFT'}
            />
          )
        }
      />

      {runs.length < 2 ? (
        <EmptyState
          icon={<GitCompare className="w-5 h-5" />}
          title="Two runs required for drift comparison"
          description="Collect and evaluate at least two audit runs to compare control-level status changes over time."
        />
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
            <div className="md:col-span-5">
              <Select
                label="Baseline Run (A)"
                aria-label="Baseline Run"
                value={runA}
                onChange={(e) => setRunA(e.target.value)}
                options={options}
              />
            </div>
            <div className="md:col-span-5">
              <Select
                label="Target Run (B)"
                aria-label="Target Run"
                value={runB}
                onChange={(e) => setRunB(e.target.value)}
                options={options}
              />
            </div>
            <div className="md:col-span-2">
              <Button
                variant="primary"
                fullWidth
                loading={loading}
                disabled={!runA || !runB}
                onClick={() => void handleCompare()}
              >
                Compare
              </Button>
            </div>
          </div>

          {error && <AlertBanner tone="error" message={error} />}

          {report && (
            <div className="space-y-4 pt-2">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Compared
                  </span>
                  <span className="font-display text-xl font-bold text-obsidian tabular-nums">
                    {report.summary.total_compared}
                  </span>
                </div>
                <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Improvements
                  </span>
                  <span className="font-display text-xl font-bold text-deepgreen tabular-nums">
                    {report.summary.improvements}
                  </span>
                </div>
                <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Regressions
                  </span>
                  <span className="font-display text-xl font-bold text-obsidian tabular-nums">
                    {report.summary.regressions}
                  </span>
                </div>
                <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Unchanged
                  </span>
                  <span className="font-display text-xl font-bold text-obsidian/70 tabular-nums">
                    {report.summary.unchanged}
                  </span>
                </div>
              </div>

              <DataTable
                columns={columns}
                rows={report.changes}
                getRowKey={(item) => item.control_code}
                emptyState={
                  <EmptyState
                    title="No controls compared"
                    description="No control deltas returned for the selected runs."
                  />
                }
              />
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
