import { useMemo, useState } from 'react'
import {
  CheckCircle2,
  ClipboardCheck,
  Eye,
  Play,
  Search,
  XCircle,
} from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { AuthUser, CheckItem, RunHistoryItem } from '../types'
import CheckDetailDrawer from './CheckDetailDrawer'
import DriftPanel from './DriftPanel'
import {
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  Input,
  Select,
  Skeleton,
  StatusPill,
  type DataTableColumn,
} from './ui'

interface AuditsChecksViewProps {
  runs: RunHistoryItem[]
  selectedRunId: string | null
  checks: CheckItem[]
  checksLoading: boolean
  currentUser: AuthUser | null
  onSelectRun: (runId: string) => Promise<void>
  onRunAudit: () => void
  onApprove: (
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) => Promise<void>
  onUnauthorized: () => void
}

type StatusFilter = 'all' | 'pass' | 'fail' | 'error' | 'pending'

function formatLocalizedDate(iso: string): string {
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

export default function AuditsChecksView({
  runs,
  selectedRunId,
  checks,
  checksLoading,
  currentUser,
  onSelectRun,
  onRunAudit,
  onApprove,
  onUnauthorized,
}: AuditsChecksViewProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [frameworkFilter, setFrameworkFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [activeCheckId, setActiveCheckId] = useState<number | null>(null)

  const selectedRun =
    runs.find((r) => r.run_id === selectedRunId) ?? runs[0] ?? null

  const activeCheck = useMemo(
    () => checks.find((c) => c.id === activeCheckId) ?? null,
    [checks, activeCheckId]
  )

  const availableFrameworks = useMemo(() => {
    const codes = new Set<string>()
    for (const c of checks) codes.add(c.framework_code)
    if (selectedRun) codes.add(selectedRun.framework_code)
    return Array.from(codes).sort()
  }, [checks, selectedRun])

  const counts = useMemo(() => {
    const passed = checks.filter((c) => c.status === 'pass').length
    const failed = checks.filter((c) => c.status === 'fail').length
    const errored = checks.filter((c) => c.status === 'error').length
    const pending = checks.filter(
      (c) => (c.status === 'fail' || c.status === 'error') && c.approval === null
    ).length
    return {
      all: checks.length,
      pass: passed,
      fail: failed,
      error: errored,
      pending,
    }
  }, [checks])

  const filteredChecks = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return checks.filter((check) => {
      if (
        frameworkFilter !== 'all' &&
        check.framework_code !== frameworkFilter
      ) {
        return false
      }
      if (statusFilter === 'pass' && check.status !== 'pass') return false
      if (statusFilter === 'fail' && check.status !== 'fail') return false
      if (statusFilter === 'error' && check.status !== 'error') return false
      if (
        statusFilter === 'pending' &&
        !((check.status === 'fail' || check.status === 'error') && check.approval === null)
      ) {
        return false
      }
      if (!query) return true
      return (
        check.control_code.toLowerCase().includes(query) ||
        check.control_title.toLowerCase().includes(query) ||
        check.reason.toLowerCase().includes(query) ||
        (check.risk_score?.owner.toLowerCase().includes(query) ?? false)
      )
    })
  }, [checks, frameworkFilter, statusFilter, searchQuery])

  const runOptions = runs.map((run) => ({
    value: run.run_id,
    label: `${run.framework_code} · ${formatLocalizedDate(run.collected_at)} (${run.passed}/${run.total})`,
  }))

  const frameworkOptions = [
    { value: 'all', label: 'All Frameworks' },
    ...availableFrameworks.map((code) => ({ value: code, label: code })),
  ]

  const statusTabs: Array<{ key: StatusFilter; label: string; count: number }> = [
    { key: 'all', label: 'All', count: counts.all },
    { key: 'pass', label: 'Pass', count: counts.pass },
    { key: 'fail', label: 'Fail', count: counts.fail },
    { key: 'error', label: 'Error', count: counts.error },
    { key: 'pending', label: 'Pending Approval', count: counts.pending },
  ]

  const columns: Array<DataTableColumn<CheckItem>> = [
    {
      key: 'control',
      header: 'Control ID',
      render: (check) => (
        <div className="flex items-center gap-2 whitespace-nowrap">
          <span className="font-mono text-xs sm:text-sm font-bold text-obsidian">
            {check.control_code}
          </span>
          <Badge variant="neutral">{check.framework_code}</Badge>
        </div>
      ),
    },
    {
      key: 'title',
      header: 'Control Name',
      render: (check) => (
        <div className="min-w-[200px] max-w-md space-y-0.5">
          <p className="text-sm font-medium text-obsidian leading-snug">
            {check.control_title}
          </p>
          {check.reason && (
            <p className="text-xs text-obsidian/60 line-clamp-1">
              {check.reason}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Compliance',
      render: (check) => (
        <StatusPill status={check.status} label={check.status.toUpperCase()} />
      ),
    },
    {
      key: 'risk',
      header: 'Risk',
      render: (check) =>
        check.risk_score ? (
          <div className="inline-flex items-center gap-1.5 whitespace-nowrap">
            <Badge
              variant={riskBadgeVariant(check.risk_score.level)}
              className="capitalize"
            >
              {check.risk_score.level}
            </Badge>
            <span className="text-xs font-mono text-obsidian/70">
              {check.risk_score.score}
            </span>
          </div>
        ) : (
          <span className="text-obsidian/45">—</span>
        ),
    },
    {
      key: 'owner',
      header: 'Owner & Due',
      render: (check) =>
        check.risk_score ? (
          <div className="text-xs whitespace-nowrap space-y-0.5">
            <p className="font-medium text-obsidian">
              {check.risk_score.owner}
            </p>
            <p className="font-mono text-obsidian/60">
              {check.risk_score.due_date ?? 'No due date'}
            </p>
          </div>
        ) : (
          <span className="text-obsidian/45">—</span>
        ),
    },
    {
      key: 'approval',
      header: 'Approval',
      render: (check) =>
        check.approval ? (
          <span
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold whitespace-nowrap ${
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
        ) : check.status === 'fail' || check.status === 'error' ? (
          <StatusPill status="pending" label="NEEDS REVIEW" />
        ) : (
          <span className="text-obsidian/45">—</span>
        ),
    },
    {
      key: 'inspect',
      header: '',
      align: 'right',
      render: (check) => (
        <Button
          variant="outline"
          size="sm"
          onClick={(e) => {
            e.stopPropagation()
            setActiveCheckId(check.id)
          }}
          leftIcon={<Eye className="w-3.5 h-3.5" />}
        >
          {check.approval === null &&
          (check.status === 'fail' || check.status === 'error')
            ? 'Review'
            : 'Details'}
        </Button>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      {/* 1. Page Header & Selected Run Summary */}
      <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
              Audits &amp; Compliance Checks
            </h2>
            {selectedRun && (
              <Badge variant="accent" className="font-mono">
                {selectedRun.framework_code}
              </Badge>
            )}
          </div>
          <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
            Inspect control-level audit findings, evidence hashes, cross-framework
            mappings, drift deltas, and human approval sign-offs.
          </p>
        </div>

        <Button
          variant="primary"
          size="md"
          onClick={onRunAudit}
          leftIcon={<Play className="w-3.5 h-3.5" />}
        >
          Run New Audit
        </Button>
      </section>

      {/* 2. Selected Run Selector & Framework/Status Summary */}
      {runs.length === 0 ? (
        <Card>
          <EmptyState
            icon={<ClipboardCheck className="w-5 h-5" />}
            title="No audit runs available"
            description="Run an initial collection & evaluation to populate control checks, risk scores, and evidence records."
            action={
              <Button variant="primary" size="sm" onClick={onRunAudit}>
                Run First Audit
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          <Card padding="sm">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
              <div className="lg:col-span-5">
                <Select
                  label="Selected Audit Run"
                  aria-label="Selected Audit Run"
                  value={selectedRun?.run_id ?? ''}
                  onChange={(e) => void onSelectRun(e.target.value)}
                  options={runOptions}
                />
              </div>

              {selectedRun && (
                <div className="lg:col-span-7 grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="rounded-md bg-pearl border border-obsidian/10 px-3 py-2">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                      Framework
                    </span>
                    <span className="text-sm font-bold text-obsidian">
                      {selectedRun.framework_code}
                    </span>
                  </div>
                  <div className="rounded-md bg-pearl border border-obsidian/10 px-3 py-2">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                      Compliance
                    </span>
                    <span className="text-sm font-mono font-bold text-deepgreen">
                      {selectedRun.compliance_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="rounded-md bg-pearl border border-obsidian/10 px-3 py-2">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                      Controls Passed
                    </span>
                    <span className="text-sm font-mono font-bold text-obsidian">
                      {selectedRun.passed}/{selectedRun.total}
                    </span>
                  </div>
                  <div className="rounded-md bg-pearl border border-obsidian/10 px-3 py-2">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                      Pending Sign-Off
                    </span>
                    <span className="text-sm font-mono font-bold text-obsidian">
                      {selectedRun.pending_approvals}
                    </span>
                  </div>
                </div>
              )}
            </div>
          </Card>

          {/* 3. Search, Framework Filter & Compliance Checks Table */}
          <Card>
            <CardHeader
              title="Control Checks Registry"
              subtitle="Click any check row or Details/Review button to inspect evidence, mappings, and submit approval."
              icon={<ClipboardCheck className="w-4 h-4" />}
              action={
                <Badge variant="neutral" className="font-mono">
                  {filteredChecks.length} of {checks.length}
                </Badge>
              }
            />

            <div className="space-y-4 mb-5">
              <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
                <div className="md:col-span-8">
                  <Input
                    aria-label="Search compliance checks"
                    placeholder="Search by control ID, title, owner, or finding..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    leftIcon={<Search className="w-4 h-4" />}
                  />
                </div>
                <div className="md:col-span-4">
                  <Select
                    aria-label="Filter by framework"
                    value={frameworkFilter}
                    onChange={(e) => setFrameworkFilter(e.target.value)}
                    options={frameworkOptions}
                  />
                </div>
              </div>

              <div
                className="flex flex-wrap gap-2"
                role="tablist"
                aria-label="Filter audit checks by status"
              >
                {statusTabs.map((tab) => {
                  const active = statusFilter === tab.key
                  return (
                    <button
                      key={tab.key}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setStatusFilter(tab.key)}
                      className={`px-3 py-1.5 rounded-md text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                        active
                          ? 'bg-obsidian text-surface'
                          : 'bg-pearl text-obsidian/70 hover:bg-obsidian/8 hover:text-obsidian'
                      }`}
                    >
                      {tab.label} ({tab.count})
                    </button>
                  )
                })}
              </div>
            </div>

            {checksLoading ? (
              <div className="space-y-3 py-2">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : (
              <DataTable
                columns={columns}
                rows={filteredChecks}
                getRowKey={(check) => check.id}
                selectedKey={activeCheckId}
                onRowSelect={(check) => setActiveCheckId(check.id)}
                emptyState={
                  <EmptyState
                    icon={<Search className="w-5 h-5" />}
                    title="No matching checks"
                    description="Adjust your search query, framework filter, or status tab."
                  />
                }
              />
            )}
          </Card>

          {/* 4. Drift Comparison */}
          <DriftPanel runs={runs} onUnauthorized={onUnauthorized} />
        </>
      )}

      {/* 5. Check Detail & Human Approval Drawer */}
      <CheckDetailDrawer
        check={activeCheck}
        currentUser={currentUser}
        onClose={() => setActiveCheckId(null)}
        onApprove={onApprove}
        onUnauthorized={onUnauthorized}
      />
    </div>
  )
}
