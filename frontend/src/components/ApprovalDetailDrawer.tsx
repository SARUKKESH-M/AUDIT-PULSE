import { useEffect, useRef, useState } from 'react'
import {
  Check,
  CheckCircle2,
  Copy,
  FileCode2,
  GitMerge,
  History,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import {
  getControlMappings,
  getEvidenceDetail,
  parseUtcTimestampMs,
  UnauthorizedError,
} from '../api'
import type {
  Approval,
  AuthUser,
  CheckItem,
  ControlMapping,
  EvidenceDetail,
} from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  EmptyState,
  Input,
  LoadingIndicator,
  SlideOverDrawer,
  StatusPill,
  Textarea,
} from './ui'

interface ApprovalDetailDrawerProps {
  check: CheckItem | null
  priorApprovals: CheckItem[]
  currentUser: AuthUser | null
  onClose: () => void
  onSubmitApproval: (
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) => Promise<Approval | null>
  onApprovalSuccess: () => Promise<void>
  onUnauthorized: () => void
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

export default function ApprovalDetailDrawer({
  check,
  priorApprovals,
  currentUser,
  onClose,
  onSubmitApproval,
  onApprovalSuccess,
  onUnauthorized,
}: ApprovalDetailDrawerProps) {
  const defaultApprover =
    currentUser?.email || currentUser?.name || 'reviewer'

  const [evidence, setEvidence] = useState<EvidenceDetail | null>(null)
  const [evidenceLoading, setEvidenceLoading] = useState(false)
  const [evidenceError, setEvidenceError] = useState<string | null>(null)

  const [mappings, setMappings] = useState<ControlMapping[]>([])
  const [mappingsLoading, setMappingsLoading] = useState(false)
  const [mappingsError, setMappingsError] = useState<string | null>(null)

  const [copiedHash, setCopiedHash] = useState(false)
  const [approverName, setApproverName] = useState(defaultApprover)
  const [comment, setComment] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null)

  const submitLockRef = useRef(false)

  useEffect(() => {
    setApproverName(currentUser?.email || currentUser?.name || 'reviewer')
  }, [currentUser, check?.id])

  useEffect(() => {
    setComment('')
    setSubmitError(null)
    setSubmitSuccess(null)
    setCopiedHash(false)
    submitLockRef.current = false

    if (!check) {
      setEvidence(null)
      setMappings([])
      setEvidenceError(null)
      setMappingsError(null)
      return
    }

    let cancelled = false

    async function loadDetails(target: CheckItem) {
      if (target.evidence_id !== null) {
        setEvidenceLoading(true)
        setEvidenceError(null)
        try {
          const ev = await getEvidenceDetail(target.evidence_id)
          if (!cancelled) setEvidence(ev)
        } catch (err) {
          if (cancelled) return
          if (err instanceof UnauthorizedError) {
            onUnauthorized()
            return
          }
          setEvidence(null)
          setEvidenceError(
            err instanceof Error
              ? err.message
              : 'Unable to load evidence artifact.'
          )
        } finally {
          if (!cancelled) setEvidenceLoading(false)
        }
      } else {
        setEvidence(null)
        setEvidenceError(null)
      }

      setMappingsLoading(true)
      setMappingsError(null)
      try {
        const mapped = await getControlMappings(target.control_id)
        if (!cancelled) setMappings(mapped)
      } catch (err) {
        if (cancelled) return
        if (err instanceof UnauthorizedError) {
          onUnauthorized()
          return
        }
        setMappings([])
        setMappingsError(
          err instanceof Error
            ? err.message
            : 'Unable to load cross-framework mappings.'
        )
      } finally {
        if (!cancelled) setMappingsLoading(false)
      }
    }

    void loadDetails(check)
    return () => {
      cancelled = true
    }
  }, [check?.id, check?.evidence_id, check?.control_id])

  async function handleCopyHash(hash: string) {
    if (!hash || !navigator.clipboard?.writeText) return
    try {
      await navigator.clipboard.writeText(hash)
      setCopiedHash(true)
      window.setTimeout(() => setCopiedHash(false), 1800)
    } catch {
      // Clipboard unavailable
    }
  }

  async function handleDecisionSubmit(decision: 'approved' | 'rejected') {
    if (!check || check.approval !== null || submitLockRef.current) return

    submitLockRef.current = true
    setSubmitting(true)
    setSubmitError(null)
    setSubmitSuccess(null)

    const cleanApprover =
      approverName.trim() || defaultApprover || 'reviewer'

    try {
      const recorded = await onSubmitApproval(
        check.id,
        cleanApprover,
        decision,
        comment.trim()
      )
      if (!recorded) return

      setComment('')
      setSubmitSuccess(
        `Decision (${recorded.decision}) recorded by ${recorded.approver}${
          recorded.ledger_seq !== null ? ` · Ledger #${recorded.ledger_seq}` : ''
        }.`
      )
      await onApprovalSuccess()
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorized()
        return
      }
      setSubmitError(
        err instanceof Error
          ? err.message
          : 'Failed to submit human approval decision.'
      )
    } finally {
      submitLockRef.current = false
      setSubmitting(false)
    }
  }

  return (
    <SlideOverDrawer
      open={Boolean(check)}
      onClose={onClose}
      title={check ? `Check #${check.id} · ${check.control_code}` : 'Approval Details'}
      subtitle={
        check ? `${check.framework_code} · Run ${check.run_id}` : undefined
      }
    >
      {check && (
        <div className="space-y-6">
          {/* Check & Control Details */}
          <div className="space-y-3 pb-4 border-b border-obsidian/10">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="neutral" className="font-mono">
                Check #{check.id}
              </Badge>
              <Badge variant="neutral" className="font-mono">
                {check.control_code}
              </Badge>
              <Badge variant="accent">{check.framework_code}</Badge>
              <StatusPill
                status={check.status}
                label={check.status.toUpperCase()}
              />
              {check.ledger_seq !== null && (
                <Badge variant="outline" className="font-mono">
                  Check Ledger #{check.ledger_seq}
                </Badge>
              )}
            </div>

            <h3 className="font-display text-lg font-bold text-obsidian leading-snug">
              {check.control_title}
            </h3>

            <p className="text-xs text-obsidian/60 font-mono">
              Evaluated {formatDateTime(check.created_at)}
            </p>

            <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 mb-1">
                Compliance Finding
              </p>
              <p className="text-xs sm:text-sm text-obsidian leading-relaxed">
                {check.reason || 'No compliance finding recorded.'}
              </p>
            </div>
          </div>

          {/* Risk Assessment */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Risk Assessment
              </h4>
            </div>

            {check.risk_score ? (
              <div className="rounded-lg bg-pearl border border-obsidian/12 p-4 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <Badge
                    variant={riskBadgeVariant(check.risk_score.level)}
                    className="capitalize"
                  >
                    {check.risk_score.level} risk
                  </Badge>
                  <span className="font-mono text-sm font-bold text-obsidian">
                    Score {check.risk_score.score}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <span className="text-obsidian/55 block">Likelihood</span>
                    <span className="font-mono font-semibold text-obsidian">
                      {Math.round(check.risk_score.likelihood * 100)}%
                    </span>
                  </div>
                  <div>
                    <span className="text-obsidian/55 block">Impact</span>
                    <span className="font-mono font-semibold text-obsidian">
                      {Math.round(check.risk_score.impact * 100)}%
                    </span>
                  </div>
                  <div>
                    <span className="text-obsidian/55 block">Owner</span>
                    <span className="font-medium text-obsidian">
                      {check.risk_score.owner}
                    </span>
                  </div>
                  <div>
                    <span className="text-obsidian/55 block">Due Date</span>
                    <span className="font-mono font-medium text-obsidian">
                      {check.risk_score.due_date ?? '—'}
                    </span>
                  </div>
                </div>
                <p className="text-xs text-obsidian/80 leading-relaxed pt-2 border-t border-obsidian/10">
                  {check.risk_score.rationale}
                </p>
              </div>
            ) : (
              <p className="text-xs text-obsidian/65 rounded-md bg-pearl border border-obsidian/10 px-3 py-2.5">
                No risk score attached to this check.
              </p>
            )}
          </div>

          {/* Evidence Details & Hash */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <FileCode2 className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Evidence Details
              </h4>
            </div>

            {check.evidence_id === null ? (
              <p className="text-xs text-obsidian/65 rounded-md bg-pearl border border-obsidian/10 px-3 py-2.5">
                No evidence artifact linked to this check.
              </p>
            ) : evidenceLoading ? (
              <LoadingIndicator
                size="sm"
                label="Loading evidence details..."
              />
            ) : evidenceError ? (
              <AlertBanner tone="error" message={evidenceError} />
            ) : evidence ? (
              <div className="rounded-lg border border-obsidian/12 bg-pearl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral" className="font-mono">
                      Evidence #{evidence.id}
                    </Badge>
                    <Badge variant="outline">{evidence.spec_kind}</Badge>
                  </div>
                  <StatusPill
                    status={
                      evidence.status === 'present'
                        ? 'pass'
                        : evidence.status === 'missing'
                        ? 'fail'
                        : 'error'
                    }
                    label={evidence.status.toUpperCase()}
                  />
                </div>
                <div className="text-xs space-y-1">
                  <p className="text-obsidian/70">
                    Source:{' '}
                    <span className="font-mono font-medium text-obsidian">
                      {evidence.source}
                    </span>
                  </p>
                  <p className="text-obsidian/60 font-mono">
                    Collected {formatDateTime(evidence.collected_at)}
                  </p>
                  <p className="text-obsidian leading-relaxed pt-1">
                    {evidence.detail}
                  </p>
                </div>

                {evidence.content_hash && (
                  <div className="rounded-md bg-obsidian text-surface p-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-cream/85">
                        SHA-256 Evidence Hash
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => void handleCopyHash(evidence.content_hash)}
                        className="text-surface/80 hover:text-surface hover:bg-surface/10 px-2 py-0.5 h-auto text-[11px]"
                        leftIcon={
                          copiedHash ? (
                            <Check className="w-3 h-3 text-cream" />
                          ) : (
                            <Copy className="w-3 h-3" />
                          )
                        }
                      >
                        {copiedHash ? 'Copied' : 'Copy'}
                      </Button>
                    </div>
                    <p className="text-[11px] font-mono break-all text-surface">
                      {evidence.content_hash}
                    </p>
                  </div>
                )}
              </div>
            ) : null}
          </div>

          {/* Cross-Framework Mappings */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <GitMerge className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Cross-Framework Mappings
              </h4>
            </div>

            {mappingsLoading ? (
              <LoadingIndicator size="sm" label="Loading mapped controls..." />
            ) : mappingsError ? (
              <AlertBanner tone="error" message={mappingsError} />
            ) : mappings.length === 0 ? (
              <EmptyState
                title="No cross-framework mappings"
                description="No equivalent controls are mapped to this control."
                className="py-4"
              />
            ) : (
              <ul className="space-y-2">
                {mappings.map((m) => (
                  <li
                    key={m.mapping_id}
                    className="rounded-md bg-pearl border border-obsidian/12 p-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <Badge variant="neutral">{m.other_framework_code}</Badge>
                        <span className="font-mono text-xs font-bold text-obsidian">
                          {m.other_control_code}
                        </span>
                      </div>
                      <Badge variant="cream" className="font-mono">
                        {Math.round(m.similarity * 100)}% match
                      </Badge>
                    </div>
                    <p className="text-xs font-medium text-obsidian">
                      {m.other_control_title}
                    </p>
                    {m.note && (
                      <p className="text-[11px] text-obsidian/65">{m.note}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Human Approval Action & Recorded Decision */}
          <div className="space-y-3 pt-4 border-t border-obsidian/15">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Human Approval Decision
              </h4>
            </div>

            {submitSuccess && (
              <AlertBanner tone="success" message={submitSuccess} />
            )}
            {submitError && (
              <AlertBanner
                tone="error"
                message={submitError}
                onDismiss={() => setSubmitError(null)}
              />
            )}

            {check.approval ? (
              <div className="rounded-lg bg-pearl border border-obsidian/15 p-4 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                      check.approval.decision === 'approved'
                        ? 'bg-deepgreen text-surface'
                        : 'bg-obsidian text-surface'
                    }`}
                  >
                    {check.approval.decision === 'approved' ? (
                      <CheckCircle2 className="w-3.5 h-3.5" />
                    ) : (
                      <XCircle className="w-3.5 h-3.5" />
                    )}
                    {check.approval.decision.toUpperCase()}
                  </span>
                  {check.approval.ledger_seq !== null && (
                    <Badge variant="outline" className="font-mono">
                      Ledger #{check.approval.ledger_seq}
                    </Badge>
                  )}
                </div>
                <p className="text-xs text-obsidian">
                  Reviewer:{' '}
                  <span className="font-semibold">
                    {check.approval.approver}
                  </span>
                </p>
                <p className="text-xs text-obsidian/60 font-mono">
                  Recorded {formatDateTime(check.approval.created_at)}
                </p>
                {check.approval.comment && (
                  <p className="text-xs text-obsidian/80 bg-surface rounded-md p-2.5 border border-obsidian/10">
                    {check.approval.comment}
                  </p>
                )}
              </div>
            ) : check.status === 'fail' || check.status === 'error' ? (
              <div className="rounded-lg bg-pearl border border-obsidian/15 p-4 space-y-3">
                <Input
                  label="Approver Identity"
                  type="text"
                  value={approverName}
                  onChange={(e) => setApproverName(e.target.value)}
                  disabled={submitting}
                  placeholder="Approver email or name"
                  aria-label="Approval Drawer Approver"
                />
                <Textarea
                  label="Remediation / Review Comment"
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  disabled={submitting}
                  placeholder="Document remediation evidence, compensating control, or rejection rationale..."
                  aria-label="Approval Drawer Comment"
                  rows={3}
                />
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button
                    type="button"
                    variant="success"
                    size="md"
                    loading={submitting}
                    disabled={submitting}
                    onClick={() => void handleDecisionSubmit('approved')}
                  >
                    Approve Check
                  </Button>
                  <Button
                    type="button"
                    variant="dark"
                    size="md"
                    loading={submitting}
                    disabled={submitting}
                    onClick={() => void handleDecisionSubmit('rejected')}
                  >
                    Reject Check
                  </Button>
                </div>
              </div>
            ) : (
              <p className="text-xs text-obsidian/65 rounded-md bg-pearl border border-obsidian/10 px-3 py-2.5">
                Control passed evaluation — no human sign-off required.
              </p>
            )}
          </div>

          {/* Prior Control Approval History Across Runs */}
          <div className="space-y-3 pt-2 border-t border-obsidian/10">
            <div className="flex items-center gap-2">
              <History className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Control Sign-Off History
              </h4>
            </div>

            {priorApprovals.length === 0 ? (
              <p className="text-xs text-obsidian/65 rounded-md bg-pearl border border-obsidian/10 px-3 py-2.5">
                No prior approval decisions recorded for {check.control_code}{' '}
                in other runs.
              </p>
            ) : (
              <ul className="space-y-2">
                {priorApprovals.map((item) => (
                  <li
                    key={item.id}
                    className="rounded-md bg-pearl border border-obsidian/12 p-3 space-y-1.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <Badge
                          variant={
                            item.approval?.decision === 'approved'
                              ? 'success'
                              : 'obsidian'
                          }
                          className="capitalize"
                        >
                          {item.approval?.decision}
                        </Badge>
                        <span className="font-mono text-obsidian/70">
                          Run {item.run_id} · Check #{item.id}
                        </span>
                      </div>
                      {item.approval?.ledger_seq !== null &&
                        item.approval?.ledger_seq !== undefined && (
                          <Badge variant="outline" className="font-mono">
                            Ledger #{item.approval.ledger_seq}
                          </Badge>
                        )}
                    </div>
                    <p className="text-obsidian">
                      By{' '}
                      <span className="font-semibold">
                        {item.approval?.approver}
                      </span>{' '}
                      ·{' '}
                      <span className="font-mono text-obsidian/60">
                        {item.approval
                          ? formatDateTime(item.approval.created_at)
                          : ''}
                      </span>
                    </p>
                    {item.approval?.comment && (
                      <p className="text-obsidian/75">{item.approval.comment}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </SlideOverDrawer>
  )
}
