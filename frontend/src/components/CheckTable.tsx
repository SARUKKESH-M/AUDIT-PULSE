import { useState } from 'react'
import { CheckCircle2, FileText, Loader2, XCircle } from 'lucide-react'
import type { CheckItem } from '../types'

interface CheckTableProps {
  checks: CheckItem[]
  onApprove: (
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) => Promise<void>
}

type FilterTab = 'all' | 'pass' | 'fail' | 'pending'

function truncateTitle(title: string): string {
  return title.length > 40 ? `${title.slice(0, 40)}...` : title
}

function statusBadgeClass(status: CheckItem['status']): string {
  if (status === 'pass') return 'bg-pass/10 text-pass'
  if (status === 'fail') return 'bg-fail/10 text-fail'
  return 'bg-error/10 text-error'
}

function riskBadgeClass(level: 'low' | 'medium' | 'high' | 'critical'): string {
  if (level === 'critical') return 'bg-fail/10 text-fail'
  if (level === 'high') return 'bg-error/10 text-error'
  if (level === 'medium') return 'bg-amber/10 text-amber'
  return 'bg-pass/10 text-pass'
}

export default function CheckTable({ checks, onApprove }: CheckTableProps) {
  const [filter, setFilter] = useState<FilterTab>('all')
  const [approvingId, setApprovingId] = useState<number | null>(null)
  const [approverName, setApproverName] = useState('reviewer')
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
    const cleanApprover = approverName.trim() || 'reviewer'
    setSubmitting(true)
    try {
      await onApprove(checkId, cleanApprover, decision, comment.trim())
      setApprovingId(null)
      setComment('')
      setApproverName('reviewer')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="bg-paper rounded-lg shadow-sm p-6 border border-edge">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-4">
        <div className="flex items-center gap-2">
          <FileText className="w-4 h-4 text-amber" />
          <h2 className="text-sm font-semibold text-muted uppercase tracking-wide">
            Checks
          </h2>
        </div>

        <div className="flex flex-wrap gap-2">
          {tabs.map((tab) => {
            const active = filter === tab.key
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setFilter(tab.key)}
                className={`px-3 py-1.5 rounded text-xs font-semibold transition-colors ${
                  active
                    ? 'bg-navy text-white'
                    : 'bg-cream text-muted hover:bg-navy/5'
                }`}
              >
                {tab.label} ({tab.count})
              </button>
            )
          })}
        </div>
      </div>

      {filteredChecks.length === 0 ? (
        <p className="text-sm text-muted py-6 text-center">
          No checks for this run. Select a run above or collect new evidence.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="table-sticky-header border-b border-edge text-xs text-muted uppercase">
                <th className="py-2.5 pr-4 font-semibold">Control</th>
                <th className="py-2.5 pr-4 font-semibold">Title</th>
                <th className="py-2.5 pr-4 font-semibold">Status</th>
                <th className="py-2.5 pr-4 font-semibold">Risk</th>
                <th className="py-2.5 pr-4 font-semibold">Owner</th>
                <th className="py-2.5 pr-4 font-semibold">Due</th>
                <th className="py-2.5 font-semibold">Approval</th>
              </tr>
            </thead>
            <tbody>
              {filteredChecks.map((check) => {
                const isEditing = approvingId === check.id
                return (
                  <tr
                    key={check.id}
                    className="border-b border-edge odd:bg-cream even:bg-paper hover:bg-amber/5 align-top"
                  >
                    <td className="py-3 pr-4 whitespace-nowrap">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-sm font-semibold text-navy">
                          {check.control_code}
                        </span>
                        <span className="bg-navy/10 text-navy px-1.5 py-0.5 rounded text-xs font-medium">
                          {check.framework_code}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 pr-4 text-sm text-navy">
                      {truncateTitle(check.control_title)}
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      <span
                        className={`px-2 py-0.5 rounded text-xs font-bold uppercase ${statusBadgeClass(
                          check.status
                        )}`}
                      >
                        {check.status.toUpperCase()}
                      </span>
                    </td>
                    <td className="py-3 pr-4 whitespace-nowrap">
                      {check.risk_score ? (
                        <div className="inline-flex items-center gap-1.5">
                          <span
                            className={`px-2 py-0.5 rounded text-xs font-semibold capitalize ${riskBadgeClass(
                              check.risk_score.level
                            )}`}
                          >
                            {check.risk_score.level}
                          </span>
                          <span className="text-xs font-mono text-muted">
                            {check.risk_score.score}
                          </span>
                        </div>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="py-3 pr-4 text-sm text-muted whitespace-nowrap">
                      {check.risk_score?.owner ?? '—'}
                    </td>
                    <td className="py-3 pr-4 text-sm font-mono text-muted whitespace-nowrap">
                      {check.risk_score?.due_date ?? '—'}
                    </td>
                    <td className="py-3 min-w-[200px]">
                      {check.approval ? (
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold ${
                            check.approval.decision === 'approved'
                              ? 'bg-pass/10 text-pass'
                              : 'bg-fail/10 text-fail'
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
                          <div className="space-y-2 bg-paper p-2.5 rounded border border-edge">
                            <input
                              type="text"
                              value={approverName}
                              onChange={(e) => setApproverName(e.target.value)}
                              placeholder="Approver name"
                              aria-label="Approver"
                              className="w-full px-2 py-1 text-xs rounded border border-edge bg-cream text-navy focus:outline-none focus:border-amber"
                            />
                            <textarea
                              value={comment}
                              onChange={(e) => setComment(e.target.value)}
                              placeholder="Remediation note..."
                              aria-label="Comment"
                              rows={2}
                              className="w-full px-2 py-1 text-xs rounded border border-edge bg-cream text-navy focus:outline-none focus:border-amber"
                            />
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                disabled={submitting}
                                onClick={() => handleSubmit(check.id, 'approved')}
                                className="inline-flex items-center gap-1 bg-pass text-white px-2.5 py-1 rounded text-xs font-semibold hover:bg-pass/90 disabled:opacity-50"
                              >
                                {submitting && (
                                  <Loader2 className="w-3 h-3 animate-spin" />
                                )}
                                Approve
                              </button>
                              <button
                                type="button"
                                disabled={submitting}
                                onClick={() => handleSubmit(check.id, 'rejected')}
                                className="inline-flex items-center gap-1 bg-fail text-white px-2.5 py-1 rounded text-xs font-semibold hover:bg-fail/90 disabled:opacity-50"
                              >
                                Reject
                              </button>
                              <button
                                type="button"
                                disabled={submitting}
                                onClick={() => {
                                  setApprovingId(null)
                                  setComment('')
                                }}
                                className="text-xs text-muted hover:text-navy px-1.5 py-1"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              setApprovingId(check.id)
                              setApproverName('reviewer')
                              setComment('')
                            }}
                            className="bg-amber text-white px-3 py-1 rounded text-xs font-semibold hover:bg-amber/90"
                          >
                            Review
                          </button>
                        )
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
