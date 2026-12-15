import { GitBranch } from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { RunHistoryItem } from '../types'
import {
  Badge,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  Skeleton,
  StatusPill,
  type DataTableColumn,
} from './ui'

interface RunTableProps {
  runs: RunHistoryItem[]
  selectedRunId: string | null
  onSelect: (runId: string) => void
  loading?: boolean
}

function formatLocalizedTimestamp(iso: string): string {
  const ms = parseUtcTimestampMs(iso)
  if (Number.isNaN(ms)) {
    return iso.slice(0, 16).replace('T', ' ')
  }
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(ms))
}

function complianceColorClass(pct: number): string {
  if (pct >= 70) return 'text-deepgreen font-semibold'
  if (pct >= 40) return 'text-accent font-semibold'
  return 'text-obsidian font-bold'
}

export default function RunTable({
  runs,
  selectedRunId,
  onSelect,
  loading = false,
}: RunTableProps) {
  if (loading && runs.length === 0) {
    return (
      <Card className="space-y-4">
        <Skeleton variant="text" className="w-36" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-12 w-full" />
      </Card>
    )
  }

  const columns: Array<DataTableColumn<RunHistoryItem>> = [
    {
      key: 'framework',
      header: 'Framework',
      render: (run) => <Badge variant="neutral">{run.framework_code}</Badge>,
    },
    {
      key: 'collected',
      header: 'Collected',
      render: (run) => (
        <span
          className="text-xs sm:text-sm text-obsidian/75 font-mono whitespace-nowrap"
          title={run.collected_at}
        >
          {formatLocalizedTimestamp(run.collected_at)}
        </span>
      ),
    },
    {
      key: 'controls',
      header: 'Controls',
      render: (run) => (
        <div className="flex items-center gap-2 whitespace-nowrap">
          <span className="text-sm text-obsidian font-mono tabular-nums">
            {run.passed}/{run.total}
          </span>
          {run.failed > 0 && (
            <span className="text-[11px] font-mono text-obsidian/60">
              ({run.failed} fail)
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'compliance',
      header: 'Compliance',
      render: (run) => (
        <span
          className={`text-sm font-mono tabular-nums ${complianceColorClass(
            run.compliance_pct
          )}`}
        >
          {run.compliance_pct.toFixed(1)}%
        </span>
      ),
    },
    {
      key: 'pending',
      header: 'Pending',
      render: (run) =>
        run.pending_approvals > 0 ? (
          <Badge variant="cream" className="font-mono tabular-nums">
            {run.pending_approvals}
          </Badge>
        ) : (
          <span className="text-xs font-mono text-obsidian/55 tabular-nums">
            0
          </span>
        ),
    },
    {
      key: 'action',
      header: 'Selection',
      align: 'right',
      render: (run) => {
        const isSelected = run.run_id === selectedRunId
        return isSelected ? (
          <StatusPill status="active" label="Selected" />
        ) : (
          <span className="text-xs font-semibold text-obsidian/65 hover:text-accent">
            Inspect
          </span>
        )
      },
    },
  ]

  return (
    <Card className="h-full flex flex-col">
      <CardHeader
        title="Run History"
        subtitle="Select an evaluation run to inspect its control checks and approvals."
        icon={<GitBranch className="w-4 h-4" />}
        action={
          <Badge variant="neutral" className="font-mono">
            {runs.length} {runs.length === 1 ? 'Run' : 'Runs'}
          </Badge>
        }
      />

      <DataTable
        columns={columns}
        rows={runs}
        getRowKey={(run) => run.run_id}
        selectedKey={selectedRunId}
        onRowSelect={(run) => onSelect(run.run_id)}
        maxHeightClassName="max-h-80"
        emptyState={
          <EmptyState
            icon={<GitBranch className="w-5 h-5" />}
            title="No runs yet"
            description="No runs yet. Collect evidence to begin."
          />
        }
      />
    </Card>
  )
}
