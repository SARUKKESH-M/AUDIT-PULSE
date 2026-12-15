import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CheckSquare, RefreshCw } from 'lucide-react'
import { getChecks, getEvidenceList, UnauthorizedError } from '../api'
import type { Approval, AuthUser, CheckItem, EvidenceDetail } from '../types'
import ApprovalDetailDrawer from './ApprovalDetailDrawer'
import ApprovalQueue, { type ApprovalQueueFilter } from './ApprovalQueue'
import { AlertBanner, Badge, Button, Card, CardHeader } from './ui'
import { useRefreshSignal } from './ui/useRefreshSignal'

interface ApprovalsViewProps {
  currentUser: AuthUser | null
  refreshSignal?: number
  onSubmitApproval: (
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) => Promise<Approval | null>
  onUnauthorized: () => void
}

export default function ApprovalsView({
  currentUser,
  refreshSignal = 0,
  onSubmitApproval,
  onUnauthorized,
}: ApprovalsViewProps) {
  const [checks, setChecks] = useState<CheckItem[]>([])
  const [evidenceItems, setEvidenceItems] = useState<EvidenceDetail[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [queueFilter, setQueueFilter] =
    useState<ApprovalQueueFilter>('pending')
  const [searchQuery, setSearchQuery] = useState('')
  const [frameworkFilter, setFrameworkFilter] = useState('all')
  const [riskLevelFilter, setRiskLevelFilter] = useState('all')
  const [selectedCheckId, setSelectedCheckId] = useState<number | null>(null)

  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  const loadApprovalsData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [allChecks, evidenceResult] = await Promise.all([
        getChecks(),
        getEvidenceList().catch((err) => {
          if (err instanceof UnauthorizedError) throw err
          return [] as EvidenceDetail[]
        }),
      ])
      setChecks(allChecks)
      setEvidenceItems(evidenceResult)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setError(
        err instanceof Error ? err.message : 'Unable to load approval queue.'
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadApprovalsData()
  }, [loadApprovalsData])

  useRefreshSignal(refreshSignal, loadApprovalsData)

  const evidenceById = useMemo(() => {
    const map = new Map<number, EvidenceDetail>()
    for (const ev of evidenceItems) {
      map.set(ev.id, ev)
    }
    return map
  }, [evidenceItems])

  const reviewableChecks = useMemo(
    () =>
      checks.filter(
        (c) => c.status === 'fail' || c.status === 'error' || c.approval !== null
      ),
    [checks]
  )

  const counts = useMemo(() => {
    const pending = reviewableChecks.filter((c) => c.approval === null).length
    const approved = reviewableChecks.filter(
      (c) => c.approval?.decision === 'approved'
    ).length
    const rejected = reviewableChecks.filter(
      (c) => c.approval?.decision === 'rejected'
    ).length
    return {
      pending,
      all_reviewable: reviewableChecks.length,
      approved,
      rejected,
    }
  }, [reviewableChecks])

  const availableFrameworks = useMemo(() => {
    const codes = new Set<string>()
    for (const c of reviewableChecks) codes.add(c.framework_code)
    return Array.from(codes).sort()
  }, [reviewableChecks])

  const frameworkOptions = [
    { value: 'all', label: 'All Frameworks' },
    ...availableFrameworks.map((code) => ({ value: code, label: code })),
  ]

  const filteredChecks = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return reviewableChecks.filter((check) => {
      if (queueFilter === 'pending' && check.approval !== null) {
        return false
      }
      if (
        queueFilter === 'approved' &&
        check.approval?.decision !== 'approved'
      ) {
        return false
      }
      if (
        queueFilter === 'rejected' &&
        check.approval?.decision !== 'rejected'
      ) {
        return false
      }
      if (
        frameworkFilter !== 'all' &&
        check.framework_code !== frameworkFilter
      ) {
        return false
      }
      if (
        riskLevelFilter !== 'all' &&
        check.risk_score?.level !== riskLevelFilter
      ) {
        return false
      }
      if (!query) return true
      return (
        String(check.id).includes(query) ||
        check.control_code.toLowerCase().includes(query) ||
        check.control_title.toLowerCase().includes(query) ||
        check.framework_code.toLowerCase().includes(query) ||
        check.reason.toLowerCase().includes(query) ||
        check.run_id.toLowerCase().includes(query) ||
        (check.approval?.approver.toLowerCase().includes(query) ?? false)
      )
    })
  }, [
    reviewableChecks,
    queueFilter,
    frameworkFilter,
    riskLevelFilter,
    searchQuery,
  ])

  const selectedCheck = useMemo(
    () => checks.find((c) => c.id === selectedCheckId) ?? null,
    [checks, selectedCheckId]
  )

  const priorApprovalsForSelected = useMemo(() => {
    if (!selectedCheck) return []
    return checks.filter(
      (c) =>
        c.id !== selectedCheck.id &&
        c.control_id === selectedCheck.control_id &&
        c.approval !== null
    )
  }, [checks, selectedCheck])

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
              Approvals
            </h2>
            <Badge
              variant={counts.pending > 0 ? 'accent' : 'success'}
              className="font-mono"
            >
              <span data-testid="approvals-pending-count">{counts.pending}</span>{' '}
              Pending
            </Badge>
          </div>
          <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
            Human-in-the-loop compliance review and cryptographic sign-off.
            Every approval or rejection is appended to the hash-chained evidence
            ledger.
          </p>
        </div>

        <Button
          variant="outline"
          size="md"
          loading={loading}
          onClick={() => void loadApprovalsData()}
          leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
        >
          Reload Queue
        </Button>
      </section>

      {error && (
        <AlertBanner
          tone="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {/* Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Pending Review
          </span>
          <p className="font-display text-2xl font-bold text-obsidian tabular-nums">
            {counts.pending}
          </p>
        </Card>
        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Total Reviewable
          </span>
          <p className="font-display text-2xl font-bold text-obsidian tabular-nums">
            {counts.all_reviewable}
          </p>
        </Card>
        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Approved
          </span>
          <p className="font-display text-2xl font-bold text-deepgreen tabular-nums">
            {counts.approved}
          </p>
        </Card>
        <Card padding="sm" className="space-y-1">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Rejected
          </span>
          <p className="font-display text-2xl font-bold text-obsidian tabular-nums">
            {counts.rejected}
          </p>
        </Card>
      </div>

      {/* Queue Card */}
      <Card>
        <CardHeader
          title="Human Review Queue"
          subtitle="Select any pending or reviewed check to inspect evidence, mappings, risk score, and submit a sign-off."
          icon={<CheckSquare className="w-4 h-4" />}
          action={
            <Badge variant="neutral" className="font-mono">
              {filteredChecks.length} Shown
            </Badge>
          }
        />

        <ApprovalQueue
          checks={filteredChecks}
          totalReviewableCount={reviewableChecks.length}
          evidenceById={evidenceById}
          loading={loading}
          error={error}
          queueFilter={queueFilter}
          searchQuery={searchQuery}
          frameworkFilter={frameworkFilter}
          riskLevelFilter={riskLevelFilter}
          frameworkOptions={frameworkOptions}
          onQueueFilterChange={setQueueFilter}
          onSearchChange={setSearchQuery}
          onFrameworkChange={setFrameworkFilter}
          onRiskLevelChange={setRiskLevelFilter}
          onSelectCheck={setSelectedCheckId}
          onRetry={() => void loadApprovalsData()}
          onResetFilters={() => {
            setQueueFilter('all_reviewable')
            setSearchQuery('')
            setFrameworkFilter('all')
            setRiskLevelFilter('all')
          }}
          counts={counts}
        />
      </Card>

      <ApprovalDetailDrawer
        check={selectedCheck}
        priorApprovals={priorApprovalsForSelected}
        currentUser={currentUser}
        onClose={() => setSelectedCheckId(null)}
        onSubmitApproval={onSubmitApproval}
        onApprovalSuccess={loadApprovalsData}
        onUnauthorized={() => onUnauthorizedRef.current()}
      />
    </div>
  )
}
