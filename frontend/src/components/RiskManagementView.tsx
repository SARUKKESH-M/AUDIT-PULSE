import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, Eye, RefreshCw, Search } from 'lucide-react'
import { getChecks, parseUtcTimestampMs, UnauthorizedError } from '../api'
import type { CheckItem, RunHistoryItem } from '../types'
import RiskDetailDrawer from './RiskDetailDrawer'
import RiskSummary from './RiskSummary'
import {
  AlertBanner,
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
import { useRefreshSignal } from './ui/useRefreshSignal'

interface RiskManagementViewProps {
  runs: RunHistoryItem[]
  refreshSignal?: number
  onUnauthorized: () => void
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

export default function RiskManagementView({
  runs,
  refreshSignal = 0,
  onUnauthorized,
}: RiskManagementViewProps) {
  const [checks, setChecks] = useState<CheckItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [runScope, setRunScope] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [levelFilter, setLevelFilter] = useState('all')
  const [frameworkFilter, setFrameworkFilter] = useState('all')
  const [ownerFilter, setOwnerFilter] = useState('all')
  const [reviewFilter, setReviewFilter] = useState('all')
  const [selectedCheckId, setSelectedCheckId] = useState<number | null>(null)

  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  const loadRisks = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const allChecks = await getChecks()
      setChecks(allChecks)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setError(
        err instanceof Error ? err.message : 'Unable to load risk records.'
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadRisks()
  }, [loadRisks])

  useRefreshSignal(refreshSignal, loadRisks)

  const allRiskChecks = useMemo(
    () => checks.filter((item) => item.risk_score !== null),
    [checks]
  )

  const scopedRiskChecks = useMemo(() => {
    if (runScope === 'all') return allRiskChecks
    return allRiskChecks.filter((item) => item.run_id === runScope)
  }, [allRiskChecks, runScope])

  const availableFrameworks = useMemo(() => {
    const codes = new Set<string>()
    for (const item of scopedRiskChecks) codes.add(item.framework_code)
    return Array.from(codes).sort()
  }, [scopedRiskChecks])

  const availableOwners = useMemo(() => {
    const owners = new Set<string>()
    for (const item of scopedRiskChecks) {
      if (item.risk_score?.owner) owners.add(item.risk_score.owner)
    }
    return Array.from(owners).sort()
  }, [scopedRiskChecks])

  const filteredRisks = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return scopedRiskChecks.filter((item) => {
      const risk = item.risk_score
      if (!risk) return false

      if (levelFilter !== 'all' && risk.level !== levelFilter) {
        return false
      }
      if (frameworkFilter !== 'all' && item.framework_code !== frameworkFilter) {
        return false
      }
      if (ownerFilter !== 'all' && risk.owner !== ownerFilter) {
        return false
      }
      if (reviewFilter === 'pending' && item.approval !== null) {
        return false
      }
      if (
        reviewFilter === 'approved' &&
        item.approval?.decision !== 'approved'
      ) {
        return false
      }
      if (
        reviewFilter === 'rejected' &&
        item.approval?.decision !== 'rejected'
      ) {
        return false
      }

      if (!query) return true
      return (
        item.control_code.toLowerCase().includes(query) ||
        item.control_title.toLowerCase().includes(query) ||
        item.framework_code.toLowerCase().includes(query) ||
        risk.owner.toLowerCase().includes(query) ||
        risk.rationale.toLowerCase().includes(query) ||
        String(risk.id).includes(query) ||
        String(item.id).includes(query)
      )
    })
  }, [
    scopedRiskChecks,
    levelFilter,
    frameworkFilter,
    ownerFilter,
    reviewFilter,
    searchQuery,
  ])

  const selectedCheck = useMemo(
    () =>
      scopedRiskChecks.find((item) => item.id === selectedCheckId) ??
      allRiskChecks.find((item) => item.id === selectedCheckId) ??
      null,
    [scopedRiskChecks, allRiskChecks, selectedCheckId]
  )

  const runOptions = useMemo(() => {
    const knownRunIds = new Set<string>()
    const opts = [{ value: 'all', label: 'All Evaluated Runs' }]
    for (const run of runs) {
      knownRunIds.add(run.run_id)
      opts.push({
        value: run.run_id,
        label: `${run.framework_code} · ${formatDateTime(run.collected_at)} (${run.failed + run.errors} flagged)`,
      })
    }
    for (const item of allRiskChecks) {
      if (!knownRunIds.has(item.run_id)) {
        knownRunIds.add(item.run_id)
        opts.push({
          value: item.run_id,
          label: `${item.framework_code} · Run ${item.run_id}`,
        })
      }
    }
    return opts
  }, [runs, allRiskChecks])

  const levelOptions = [
    { value: 'all', label: 'All Severities' },
    { value: 'critical', label: 'Critical' },
    { value: 'high', label: 'High' },
    { value: 'medium', label: 'Medium' },
    { value: 'low', label: 'Low' },
  ]

  const frameworkOptions = [
    { value: 'all', label: 'All Frameworks' },
    ...availableFrameworks.map((code) => ({ value: code, label: code })),
  ]

  const ownerOptions = [
    { value: 'all', label: 'All Owners' },
    ...availableOwners.map((owner) => ({ value: owner, label: owner })),
  ]

  const reviewOptions = [
    { value: 'all', label: 'All Sign-Off States' },
    { value: 'pending', label: 'Pending Review' },
    { value: 'approved', label: 'Approved' },
    { value: 'rejected', label: 'Rejected' },
  ]

  const columns: Array<DataTableColumn<CheckItem>> = [
    {
      key: 'id',
      header: 'Risk / Check',
      render: (item) => (
        <div className="whitespace-nowrap space-y-0.5">
          <span className="font-mono text-xs font-bold text-obsidian block">
            Risk #{item.risk_score?.id}
          </span>
          <span className="font-mono text-[11px] text-obsidian/55 block">
            Check #{item.id}
          </span>
        </div>
      ),
    },
    {
      key: 'control',
      header: 'Control',
      render: (item) => (
        <div className="min-w-[200px] max-w-sm space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-obsidian">
              {item.control_code}
            </span>
            <Badge variant="neutral">{item.framework_code}</Badge>
          </div>
          <p className="text-xs text-obsidian/80 leading-snug line-clamp-2">
            {item.control_title}
          </p>
        </div>
      ),
    },
    {
      key: 'level',
      header: 'Severity & Score',
      render: (item) => {
        const risk = item.risk_score!
        return (
          <div className="flex items-center gap-2 whitespace-nowrap">
            <Badge variant={riskBadgeVariant(risk.level)} className="capitalize">
              {risk.level}
            </Badge>
            <span className="font-mono text-xs font-bold text-obsidian">
              {risk.score}
            </span>
          </div>
        )
      },
    },
    {
      key: 'factors',
      header: 'Likelihood / Impact',
      render: (item) => {
        const risk = item.risk_score!
        return (
          <span className="font-mono text-xs text-obsidian/80 whitespace-nowrap">
            {Math.round(risk.likelihood * 100)}% /{' '}
            {Math.round(risk.impact * 100)}%
          </span>
        )
      },
    },
    {
      key: 'owner',
      header: 'Owner & Due Date',
      render: (item) => {
        const risk = item.risk_score!
        return (
          <div className="text-xs whitespace-nowrap space-y-0.5">
            <p className="font-medium text-obsidian">{risk.owner}</p>
            <p className="font-mono text-obsidian/60">
              {risk.due_date ?? 'No due date'}
            </p>
          </div>
        )
      },
    },
    {
      key: 'status',
      header: 'Sign-Off State',
      render: (item) =>
        item.approval ? (
          <StatusPill
            status={item.approval.decision === 'approved' ? 'pass' : 'fail'}
            label={item.approval.decision.toUpperCase()}
          />
        ) : (
          <StatusPill status="pending" label="PENDING" />
        ),
    },
    {
      key: 'inspect',
      header: '',
      align: 'right',
      render: (item) => (
        <Button
          variant="outline"
          size="sm"
          onClick={(e) => {
            e.stopPropagation()
            setSelectedCheckId(item.id)
          }}
          leftIcon={<Eye className="w-3.5 h-3.5" />}
        >
          Inspect
        </Button>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
              Risk Management
            </h2>
            <Badge variant="cream" className="font-mono">
              {scopedRiskChecks.length}{' '}
              {scopedRiskChecks.length === 1 ? 'Risk' : 'Risks'}
            </Badge>
          </div>
          <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
            Inspect deterministic likelihood × impact risk scores, severity
            exposure, SLA due dates, owners, and linked evidence across failed
            and errored compliance controls.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="md"
            loading={loading}
            onClick={() => void loadRisks()}
            leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
          >
            Reload Risks
          </Button>
        </div>
      </section>

      {error && (
        <AlertBanner
          tone="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {/* Overview Statistics & Severity Distribution */}
      <RiskSummary riskChecks={scopedRiskChecks} loading={loading} />

      {/* Search, Filters & Risk Inventory */}
      <Card>
        <CardHeader
          title="Risk Register"
          subtitle="Click any risk row or Inspect button to review score rationale, control linkage, and underlying evidence."
          icon={<AlertTriangle className="w-4 h-4" />}
          action={
            <Badge variant="neutral" className="font-mono">
              {filteredRisks.length} of {scopedRiskChecks.length}
            </Badge>
          }
        />

        <div className="space-y-4 mb-5">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
            <div className="md:col-span-6">
              <Input
                aria-label="Search risk inventory"
                placeholder="Search by control ID, title, owner, rationale, or ID..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                leftIcon={<Search className="w-4 h-4" />}
              />
            </div>
            <div className="md:col-span-6">
              <Select
                aria-label="Filter by audit run scope"
                value={runScope}
                onChange={(e) => setRunScope(e.target.value)}
                options={runOptions}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <Select
              aria-label="Filter by risk level"
              value={levelFilter}
              onChange={(e) => setLevelFilter(e.target.value)}
              options={levelOptions}
            />
            <Select
              aria-label="Filter by risk framework"
              value={frameworkFilter}
              onChange={(e) => setFrameworkFilter(e.target.value)}
              options={frameworkOptions}
            />
            <Select
              aria-label="Filter by risk owner"
              value={ownerFilter}
              onChange={(e) => setOwnerFilter(e.target.value)}
              options={ownerOptions}
            />
            <Select
              aria-label="Filter by check sign-off state"
              value={reviewFilter}
              onChange={(e) => setReviewFilter(e.target.value)}
              options={reviewOptions}
            />
          </div>
        </div>

        {loading ? (
          <div className="space-y-3">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : error ? (
          <EmptyState
            icon={<AlertTriangle className="w-5 h-5" />}
            title="Unable to load risk register"
            description={error}
            action={
              <Button
                variant="primary"
                size="sm"
                onClick={() => void loadRisks()}
              >
                Retry Loading
              </Button>
            }
          />
        ) : scopedRiskChecks.length === 0 ? (
          <EmptyState
            icon={<AlertTriangle className="w-5 h-5 text-deepgreen" />}
            title="No risk records available"
            description="No evaluated controls currently carry a risk score. Collect and evaluate an audit run to populate risk assessments."
          />
        ) : filteredRisks.length === 0 ? (
          <EmptyState
            icon={<Search className="w-5 h-5" />}
            title="No matching risk records"
            description="Try adjusting your search query, severity filter, framework, owner, or sign-off state filter."
            action={
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSearchQuery('')
                  setRunScope('all')
                  setLevelFilter('all')
                  setFrameworkFilter('all')
                  setOwnerFilter('all')
                  setReviewFilter('all')
                }}
              >
                Reset Filters
              </Button>
            }
          />
        ) : (
          <DataTable
            columns={columns}
            rows={filteredRisks}
            getRowKey={(item) => item.id}
            selectedKey={selectedCheckId}
            onRowSelect={(item) => setSelectedCheckId(item.id)}
          />
        )}
      </Card>

      <RiskDetailDrawer
        check={selectedCheck}
        onClose={() => setSelectedCheckId(null)}
        onUnauthorized={() => onUnauthorizedRef.current()}
      />
    </div>
  )
}
