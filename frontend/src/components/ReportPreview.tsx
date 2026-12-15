import { AlertTriangle, FileCheck2, ShieldCheck } from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { CheckItem, Dashboard, RunHistoryItem } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  Skeleton,
  StatusPill,
  type DataTableColumn,
} from './ui'

interface ReportPreviewProps {
  dashboard: Dashboard | null
  selectedRun: RunHistoryItem | null
  checks: CheckItem[]
  loading: boolean
  error: string | null
  onRetry: () => void
}

function formatDateTime(iso: string): string {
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

function riskBadgeVariant(
  level: 'low' | 'medium' | 'high' | 'critical'
): 'success' | 'cream' | 'accent' | 'obsidian' {
  if (level === 'critical') return 'obsidian'
  if (level === 'high') return 'accent'
  if (level === 'medium') return 'cream'
  return 'success'
}

export default function ReportPreview({
  dashboard,
  selectedRun,
  checks,
  loading,
  error,
  onRetry,
}: ReportPreviewProps) {
  const failedChecks = checks.filter(
    (c) => c.status === 'fail' || c.status === 'error'
  )
  const pendingApprovals = failedChecks.filter((c) => c.approval === null).length

  const columns: Array<DataTableColumn<CheckItem>> = [
    {
      key: 'control',
      header: 'Control',
      render: (item) => (
        <div className="min-w-[180px] max-w-md space-y-0.5">
          <span className="font-mono text-xs font-bold text-obsidian block">
            {item.control_code}
          </span>
          <p className="text-xs text-obsidian/80 leading-snug line-clamp-1">
            {item.control_title}
          </p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Check Result',
      render: (item) => (
        <StatusPill status={item.status} label={item.status.toUpperCase()} />
      ),
    },
    {
      key: 'risk',
      header: 'Risk Info',
      render: (item) =>
        item.risk_score ? (
          <div className="flex items-center gap-1.5 whitespace-nowrap">
            <Badge
              variant={riskBadgeVariant(item.risk_score.level)}
              className="capitalize"
            >
              {item.risk_score.level}
            </Badge>
            <span className="font-mono text-xs text-obsidian/75">
              {item.risk_score.score}
            </span>
          </div>
        ) : (
          <span className="text-xs text-obsidian/45">—</span>
        ),
    },
    {
      key: 'approval',
      header: 'Human Sign-Off',
      render: (item) =>
        item.approval ? (
          <div className="text-xs whitespace-nowrap">
            <span className="font-semibold capitalize text-obsidian">
              {item.approval.decision}
            </span>
            <span className="block text-[11px] text-obsidian/60">
              {item.approval.approver}
            </span>
          </div>
        ) : item.status === 'fail' || item.status === 'error' ? (
          <StatusPill status="pending" label="PENDING" />
        ) : (
          <span className="text-xs text-obsidian/45">—</span>
        ),
    },
    {
      key: 'ledger',
      header: 'Ledger Seq',
      align: 'right',
      render: (item) => (
        <span className="font-mono text-xs text-obsidian/70">
          {item.ledger_seq !== null ? `#${item.ledger_seq}` : '—'}
        </span>
      ),
    },
  ]

  return (
    <Card>
      <CardHeader
        title="Live Audit Report Summary & Preview"
        subtitle="Structured preview assembled from actual backend run, check, risk, and ledger endpoints. Exported CSV/PDF binaries are compiled directly on the server when downloaded."
        icon={<FileCheck2 className="w-4 h-4" />}
        action={
          selectedRun && (
            <Badge variant="neutral" className="font-mono">
              Run {selectedRun.run_id}
            </Badge>
          )
        }
      />

      {error && (
        <div className="mb-4">
          <AlertBanner tone="error" message={error} />
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : error ? (
        <EmptyState
          icon={<AlertTriangle className="w-5 h-5" />}
          title="Unable to load report preview"
          description={error}
          action={
            <Button variant="primary" size="sm" onClick={onRetry}>
              Retry Loading
            </Button>
          }
        />
      ) : !selectedRun ? (
        <EmptyState
          icon={<FileCheck2 className="w-5 h-5" />}
          title="No audit runs available to preview"
          description="Run an initial collection and evaluation workflow to generate compliance check data for export."
        />
      ) : (
        <div className="space-y-6">
          {/* Document-style metadata header */}
          <div className="rounded-lg bg-pearl border border-obsidian/12 p-4 sm:p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-3 border-b border-obsidian/10">
              <div>
                <h3 className="font-display text-base sm:text-lg font-bold text-obsidian">
                  AuditPulse Compliance Audit Report
                </h3>
                <p className="text-xs text-obsidian/65">
                  Run {selectedRun.run_id} · Collected{' '}
                  {formatDateTime(selectedRun.collected_at)}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="accent" className="font-mono">
                  {selectedRun.framework_code}
                </Badge>
                {dashboard && (
                  <StatusPill
                    status={dashboard.ledger.verification_ok ? 'pass' : 'fail'}
                    label={
                      dashboard.ledger.verification_ok
                        ? 'LEDGER VERIFIED'
                        : 'LEDGER TAMPER ALERT'
                    }
                  />
                )}
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
              <div>
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Compliance
                </span>
                <span className="font-mono text-sm font-bold text-deepgreen">
                  {selectedRun.compliance_pct.toFixed(1)}%
                </span>
              </div>
              <div>
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Controls Checked
                </span>
                <span className="font-mono text-sm font-bold text-obsidian">
                  {checks.length || selectedRun.total}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Failed / Error
                </span>
                <span className="font-mono text-sm font-bold text-obsidian">
                  {selectedRun.failed + selectedRun.errors}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Pending Approvals
                </span>
                <span className="font-mono text-sm font-bold text-obsidian">
                  {pendingApprovals}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Ledger Entries
                </span>
                <span className="font-mono text-sm font-bold text-obsidian">
                  {dashboard?.ledger.entry_count ?? '—'}
                </span>
              </div>
            </div>
          </div>

          {/* Failed checks & risk highlights */}
          {failedChecks.length > 0 && (
            <div className="space-y-2.5">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-accent" />
                <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                  Failed &amp; Errored Control Findings ({failedChecks.length})
                </h4>
              </div>
              <ul className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {failedChecks.map((item) => (
                  <li
                    key={item.id}
                    className="rounded-md bg-pearl border border-obsidian/12 p-3 space-y-1.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-obsidian">
                        {item.control_code}
                      </span>
                      {item.risk_score && (
                        <Badge
                          variant={riskBadgeVariant(item.risk_score.level)}
                          className="capitalize"
                        >
                          {item.risk_score.level} ({item.risk_score.score})
                        </Badge>
                      )}
                    </div>
                    <p className="font-medium text-obsidian">
                      {item.control_title}
                    </p>
                    <p className="text-obsidian/70 leading-relaxed">
                      {item.reason}
                    </p>
                    {item.risk_score && (
                      <p className="font-mono text-[11px] text-obsidian/60">
                        Owner: {item.risk_score.owner} · Due:{' '}
                        {item.risk_score.due_date ?? 'Not set'}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Control Results Table */}
          {checks.length === 0 ? (
            <EmptyState
              icon={<FileCheck2 className="w-5 h-5" />}
              title="No control check details loaded"
              description="This run does not currently have check rows returned by GET /checks."
            />
          ) : (
            <DataTable
              columns={columns}
              rows={checks}
              getRowKey={(item) => item.id}
            />
          )}
        </div>
      )}
    </Card>
  )
}
