import { CheckCircle2, Eye, Search, ShieldCheck, XCircle } from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { CheckItem, EvidenceDetail } from '../types'
import {
  Badge,
  Button,
  DataTable,
  EmptyState,
  Input,
  Select,
  Skeleton,
  StatusPill,
  type DataTableColumn,
} from './ui'

export type ApprovalQueueFilter =
  | 'pending'
  | 'all_reviewable'
  | 'approved'
  | 'rejected'

interface ApprovalQueueProps {
  checks: CheckItem[]
  totalReviewableCount: number
  evidenceById: Map<number, EvidenceDetail>
  loading: boolean
  error: string | null
  queueFilter: ApprovalQueueFilter
  searchQuery: string
  frameworkFilter: string
  riskLevelFilter: string
  frameworkOptions: Array<{ value: string; label: string }>
  onQueueFilterChange: (next: ApprovalQueueFilter) => void
  onSearchChange: (next: string) => void
  onFrameworkChange: (next: string) => void
  onRiskLevelChange: (next: string) => void
  onSelectCheck: (checkId: number) => void
  onRetry: () => void
  onResetFilters: () => void
  counts: {
    pending: number
    all_reviewable: number
    approved: number
    rejected: number
  }
}

function formatDateTime(iso: string): string {
  const ms = parseUtcTimestampMs(iso)
  if (Number.isNaN(ms)) return iso
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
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

export default function ApprovalQueue({
  checks,
  totalReviewableCount,
  evidenceById,
  loading,
  error,
  queueFilter,
  searchQuery,
  frameworkFilter,
  riskLevelFilter,
  frameworkOptions,
  onQueueFilterChange,
  onSearchChange,
  onFrameworkChange,
  onRiskLevelChange,
  onSelectCheck,
  onRetry,
  onResetFilters,
  counts,
}: ApprovalQueueProps) {
  const filterTabs: Array<{
    key: ApprovalQueueFilter
    label: string
    count: number
  }> = [
    { key: 'pending', label: 'Pending Review', count: counts.pending },
    {
      key: 'all_reviewable',
      label: 'All Reviewable',
      count: counts.all_reviewable,
    },
    { key: 'approved', label: 'Approved', count: counts.approved },
    { key: 'rejected', label: 'Rejected', count: counts.rejected },
  ]

  const riskOptions = [
    { value: 'all', label: 'All Risk Levels' },
    { value: 'critical', label: 'Critical' },
    { value: 'high', label: 'High' },
    { value: 'medium', label: 'Medium' },
    { value: 'low', label: 'Low' },
  ]

  const columns: Array<DataTableColumn<CheckItem>> = [
    {
      key: 'checkId',
      header: 'Check ID',
      render: (check) => (
        <div className="whitespace-nowrap space-y-0.5">
          <span className="font-mono text-xs font-bold text-obsidian block">
            #{check.id}
          </span>
          <span className="font-mono text-[11px] text-obsidian/55 block">
            {check.run_id}
          </span>
        </div>
      ),
    },
    {
      key: 'control',
      header: 'Control',
      render: (check) => (
        <div className="min-w-[190px] max-w-sm space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-obsidian">
              {check.control_code}
            </span>
            <Badge variant="neutral">{check.framework_code}</Badge>
          </div>
          <p className="text-xs text-obsidian/85 leading-snug line-clamp-2">
            {check.control_title}
          </p>
        </div>
      ),
    },
    {
      key: 'risk',
      header: 'Risk Level',
      render: (check) =>
        check.risk_score ? (
          <div className="flex items-center gap-1.5 whitespace-nowrap">
            <Badge
              variant={riskBadgeVariant(check.risk_score.level)}
              className="capitalize"
            >
              {check.risk_score.level}
            </Badge>
            <span className="font-mono text-xs text-obsidian/70">
              {check.risk_score.score}
            </span>
          </div>
        ) : (
          <span className="text-xs text-obsidian/45">—</span>
        ),
    },
    {
      key: 'evidence',
      header: 'Evidence',
      render: (check) => {
        const linked =
          check.evidence_id !== null
            ? evidenceById.get(check.evidence_id) ?? null
            : null
        return (
          <div className="min-w-[170px] max-w-xs space-y-0.5 text-xs">
            {linked ? (
              <>
                <div className="flex items-center gap-1.5">
                  <Badge variant="neutral" className="font-mono">
                    {linked.spec_kind}
                  </Badge>
                  <span className="font-mono text-[11px] text-obsidian/65">
                    {linked.status}
                  </span>
                </div>
                {linked.content_hash && (
                  <p className="font-mono text-[11px] text-obsidian/55 truncate">
                    {linked.content_hash.slice(0, 12)}…
                  </p>
                )}
              </>
            ) : check.evidence_id !== null ? (
              <span className="font-mono text-obsidian/75">
                Evidence #{check.evidence_id}
              </span>
            ) : (
              <span className="text-obsidian/45">No evidence linked</span>
            )}
          </div>
        )
      },
    },
    {
      key: 'status',
      header: 'Approval Status',
      render: (check) =>
        check.approval ? (
          <div className="space-y-0.5 whitespace-nowrap">
            <span
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold ${
                check.approval.decision === 'approved'
                  ? 'bg-deepgreen/12 text-deepgreen border border-deepgreen/25'
                  : 'bg-obsidian text-surface border border-obsidian'
              }`}
            >
              {check.approval.decision === 'approved' ? (
                <CheckCircle2 className="w-3.5 h-3.5" />
              ) : (
                <XCircle className="w-3.5 h-3.5" />
              )}
              {check.approval.decision}
            </span>
            <p className="text-[11px] text-obsidian/60 truncate max-w-[150px]">
              {check.approval.approver}
            </p>
          </div>
        ) : (
          <StatusPill status="pending" label="PENDING" />
        ),
    },
    {
      key: 'submitted',
      header: 'Submitted',
      render: (check) => (
        <span className="font-mono text-xs text-obsidian/70 whitespace-nowrap">
          {formatDateTime(check.created_at)}
        </span>
      ),
    },
    {
      key: 'action',
      header: '',
      align: 'right',
      render: (check) => (
        <Button
          variant={check.approval === null ? 'primary' : 'outline'}
          size="sm"
          onClick={(e) => {
            e.stopPropagation()
            onSelectCheck(check.id)
          }}
          leftIcon={<Eye className="w-3.5 h-3.5" />}
        >
          {check.approval === null ? 'Review' : 'History'}
        </Button>
      ),
    },
  ]

  return (
    <div className="space-y-5">
      {/* Status Tabs & Search/Filter Controls */}
      <div className="space-y-4">
        <div
          className="flex flex-wrap items-center gap-2"
          role="tablist"
          aria-label="Approval status filter"
        >
          {filterTabs.map((tab) => {
            const active = queueFilter === tab.key
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onQueueFilterChange(tab.key)}
                className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-semibold transition-colors border ${
                  active
                    ? 'bg-obsidian text-surface border-obsidian'
                    : 'bg-pearl text-obsidian/75 border-obsidian/12 hover:bg-cream/60 hover:text-obsidian'
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`font-mono px-1.5 py-0.2 rounded text-[11px] ${
                    active
                      ? 'bg-surface/15 text-surface'
                      : 'bg-surface text-obsidian/70'
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            )
          })}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-6">
            <Input
              aria-label="Search approval queue"
              placeholder="Search check ID, control ID, title, finding, or approver..."
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
              leftIcon={<Search className="w-4 h-4" />}
            />
          </div>
          <div className="md:col-span-3">
            <Select
              aria-label="Filter approvals by framework"
              value={frameworkFilter}
              onChange={(e) => onFrameworkChange(e.target.value)}
              options={frameworkOptions}
            />
          </div>
          <div className="md:col-span-3">
            <Select
              aria-label="Filter approvals by risk level"
              value={riskLevelFilter}
              onChange={(e) => onRiskLevelChange(e.target.value)}
              options={riskOptions}
            />
          </div>
        </div>
      </div>

      {/* Table / Empty / Error / Skeleton States */}
      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : error ? (
        <EmptyState
          icon={<ShieldCheck className="w-5 h-5" />}
          title="Unable to load approval queue"
          description={error}
          action={
            <Button variant="primary" size="sm" onClick={onRetry}>
              Retry Loading
            </Button>
          }
        />
      ) : totalReviewableCount === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="w-5 h-5 text-deepgreen" />}
          title="No checks require review"
          description="All evaluated checks have passed without human remediation findings."
        />
      ) : checks.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="w-5 h-5 text-deepgreen" />}
          title={
            queueFilter === 'pending' &&
            !searchQuery.trim() &&
            frameworkFilter === 'all' &&
            riskLevelFilter === 'all'
              ? 'Approval queue cleared'
              : 'No matching approval items'
          }
          description={
            queueFilter === 'pending' &&
            !searchQuery.trim() &&
            frameworkFilter === 'all' &&
            riskLevelFilter === 'all'
              ? 'Every failed or errored control check has received a recorded human decision.'
              : 'Try switching status tabs or clearing search and framework filters.'
          }
          action={
            queueFilter === 'pending' &&
            !searchQuery.trim() &&
            frameworkFilter === 'all' &&
            riskLevelFilter === 'all' ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => onQueueFilterChange('all_reviewable')}
              >
                View All Reviewable
              </Button>
            ) : (
              <Button variant="outline" size="sm" onClick={onResetFilters}>
                Reset Filters
              </Button>
            )
          }
        />
      ) : (
        <DataTable
          columns={columns}
          rows={checks}
          getRowKey={(check) => check.id}
          onRowSelect={(check) => onSelectCheck(check.id)}
        />
      )}
    </div>
  )
}
