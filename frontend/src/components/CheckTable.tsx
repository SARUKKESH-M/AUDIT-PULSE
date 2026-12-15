import { useState } from 'react'
import { CheckCircle2, FileText, XCircle } from 'lucide-react'
import type { CheckItem } from '../types'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Skeleton,
  StatusPill,
  Textarea,
} from './ui'

interface CheckTableProps {
  checks: CheckItem[]
  onApprove: (
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) => Promise<void>
  selectedRunLabel?: string | null
  defaultApprover?: string
  loading?: boolean
}

type FilterTab = 'all' | 'pass' | 'fail' | 'pending'

function truncateTitle(title: string): string {
  return title.length > 40 ? `${title.slice(0, 40)}...` : title
}

function riskBadgeVariant(
  level: 'low' | 'medium' | 'high' | 'critical'
): 'success' | 'cream' | 'accent' | 'obsidian' {
  if (level === 'critical') return 'obsidian'
  if (level === 'high') return 'accent'
  if (level === 'medium') return 'cream'
  return 'success'
}

export default function CheckTable({
  checks,
  onApprove,
  selectedRunLabel = null,
  defaultApprover = 'reviewer',
  loading = false,
}: CheckTableProps) {
  const [filter, setFilter] = useState<FilterTab>('all')
  const [approvingId, setApprovingId] = useState<number | null>(null)
  const [approverName, setApproverName] = useState(defaultApprover)
  const [comment, setComment] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const passChecks = checks.filter((c) => c.status === 'pass')
  const failChecks = checks.filter((c) => c.status === 'fail')
  const pendingChecks = checks.filter(
    (c) => (c.status === 'fail' || c.status === 'error') && c.approval === null
  )

  const filteredChecks =
    filter === 'all'
      ? checks
      : filter === 'pass'
      ? passChecks
      : filter === 'fail'
      ? failChecks
      : pendingChecks

  const tabs: Array<{ key: FilterTab; label: string; count: number }> = [
    { key: 'all', label: 'All', count: checks.length },
    { key: 'pass', label: 'Pass', count: passChecks.length },
    { key: 'fail', label: 'Fail', count: failChecks.length },
    { key: 'pending', label: 'Pending', count: pendingChecks.length },
  ]

  async function handleSubmit(
    checkId: number,
    decision: 'approved' | 'rejected'
  ) {
    const cleanApprover = approverName.trim() || defaultApprover || 'reviewer'
    setSubmitting(true)
    try {
      await onApprove(checkId, cleanApprover, decision, comment.trim())
      setApprovingId(null)
      setComment('')
      setApproverName(defaultApprover)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Card>
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-4">
        <div className="flex flex-wrap items-center gap-2.5">
          <FileText className="w-4 h-4 text-accent" />
          <h2 className="text-sm font-semibold text-obsidian uppercase tracking-wider">
            Checks
          </h2>
          {selectedRunLabel && (
            <Badge variant="neutral" className="font-mono">
              {selectedRunLabel}
            </Badge>
          )}
        </div>

        <div
          className="flex flex-wrap gap-2"
          role="tablist"
          aria-label="Filter checks"
        >
          {tabs.map((tab) => {
            const active = filter === tab.key
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setFilter(tab.key)}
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

      {loading ? (
        <div className="space-y-3 py-2">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : filteredChecks.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-5 h-5" />}
          title="No matching checks"
          description="No checks for this run. Select a run above or collect new evidence."
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="table-sticky-header border-b border-obsidian/15 text-[11px] font-semibold uppercase tracking-wider text-obsidian/60">
                <th className="py-2.5 pr-4">Control</th>
                <th className="py-2.5 pr-4">Title</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 pr-4">Risk</th>
                <th className="py-2.5 pr-4">Owner</th>
                <th className="py-2.5 pr-4">Due</th>
                <th className="py-2.5">Approval</th>
              </tr>
            </thead>
            <tbody>
              {filteredChecks.map((check) => {
                const isEditing = approvingId === check.id
                return (
                  <tr
                    key={check.id}
                    className="border-b border-obsidian/10 odd:bg-pearl/60 even:bg-surface hover:bg-cream/35 align-top transition-colors"
                  >
                    <td className="py-3 pr-4 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-semibold text-obsidian">
                          {check.control_code}
                        </span>
                        <Badge variant="neutral">{check.framework_code}</Badge>
                      </div>
                    </td>
                    <td
                      className="py-3 pr-4 text-sm text-obsidian"
                      title={check.control_title}
                    >
                      {truncateTitle(check.control_title)}
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      <StatusPill
                        status={check.status}
                        label={check.status.toUpperCase()}
                      />
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      {check.risk_score ? (
                        <div className="inline-flex items-center gap-1.5">
                          <Badge
                            variant={riskBadgeVariant(check.risk_score.level)}
                            className="capitalize"
                          >
                            {check.risk_score.level}
                          </Badge>
                          <span className="text-xs font-mono text-obsidian/65">
                            {check.risk_score.score}
                          </span>
                        </div>
                      ) : (
                        <span className="text-obsidian/45">—</span>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-sm text-obsidian/70 whitespace-nowrap">
                      {check.risk_score?.owner ?? '—'}
                    </td>
                    <td className="py-3 pr-4 text-sm font-mono text-obsidian/70 whitespace-nowrap">
                      {check.risk_score?.due_date ?? '—'}
                    </td>
                    <td className="py-3 min-w-[200px]">
                      {check.approval ? (
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold ${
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
                          {check.approval.approver} {check.approval.decision}
                        </span>
                      ) : check.status === 'fail' || check.status === 'error' ? (
                        isEditing ? (
                          <div className="space-y-2.5 bg-surface p-3 rounded-md border border-obsidian/15 shadow-card">
                            <Input
                              type="text"
                              value={approverName}
                              onChange={(e) => setApproverName(e.target.value)}
                              placeholder="Approver name"
                              aria-label="Approver"
                              className="py-1 text-xs"
                            />
                            <Textarea
                              value={comment}
                              onChange={(e) => setComment(e.target.value)}
                              placeholder="Remediation note..."
                              aria-label="Comment"
                              rows={2}
                              className="py-1 text-xs"
                            />
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                variant="success"
                                size="sm"
                                loading={submitting}
                                onClick={() => handleSubmit(check.id, 'approved')}
                              >
                                Approve
                              </Button>
                              <Button
                                variant="dark"
                                size="sm"
                                loading={submitting}
                                onClick={() => handleSubmit(check.id, 'rejected')}
                              >
                                Reject
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                disabled={submitting}
                                onClick={() => {
                                  setApprovingId(null)
                                  setComment('')
                                }}
                              >
                                Cancel
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <Button
                            variant="primary"
                            size="sm"
                            onClick={() => {
                              setApprovingId(check.id)
                              setApproverName(defaultApprover)
                              setComment('')
                            }}
                          >
                            Review
                          </Button>
                        )
                      ) : (
                        <span className="text-obsidian/45">—</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
