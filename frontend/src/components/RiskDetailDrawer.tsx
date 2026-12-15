import { useEffect, useState } from 'react'
import { Check, Copy, FileCode2, ShieldAlert } from 'lucide-react'
import {
  getEvidenceDetail,
  parseUtcTimestampMs,
  UnauthorizedError,
} from '../api'
import type { CheckItem, EvidenceDetail } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  LoadingIndicator,
  SlideOverDrawer,
  StatusPill,
} from './ui'

interface RiskDetailDrawerProps {
  check: CheckItem | null
  onClose: () => void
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

export default function RiskDetailDrawer({
  check,
  onClose,
  onUnauthorized,
}: RiskDetailDrawerProps) {
  const [evidence, setEvidence] = useState<EvidenceDetail | null>(null)
  const [evidenceLoading, setEvidenceLoading] = useState(false)
  const [evidenceError, setEvidenceError] = useState<string | null>(null)
  const [copiedHash, setCopiedHash] = useState(false)

  useEffect(() => {
    setCopiedHash(false)

    if (!check || check.evidence_id === null) {
      setEvidence(null)
      setEvidenceLoading(false)
      setEvidenceError(null)
      return
    }

    const evidenceId = check.evidence_id
    let cancelled = false

    async function loadEvidence() {
      setEvidenceLoading(true)
      setEvidenceError(null)
      try {
        const detail = await getEvidenceDetail(evidenceId)
        if (!cancelled) setEvidence(detail)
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
            : 'Unable to load related evidence artifact.'
        )
      } finally {
        if (!cancelled) setEvidenceLoading(false)
      }
    }

    void loadEvidence()
    return () => {
      cancelled = true
    }
  }, [check?.id, check?.evidence_id])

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

  const risk = check?.risk_score ?? null

  return (
    <SlideOverDrawer
      open={Boolean(check && risk)}
      onClose={onClose}
      title={
        check && risk
          ? `${check.control_code} · Risk #${risk.id}`
          : 'Risk Assessment Details'
      }
      subtitle={
        check
          ? `${check.framework_code} · Check #${check.id} · Run ${check.run_id}`
          : undefined
      }
    >
      {check && risk && (
        <div className="space-y-6">
          {/* Header & Severity Classification */}
          <div className="space-y-3 pb-4 border-b border-obsidian/10">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="neutral" className="font-mono">
                {check.control_code}
              </Badge>
              <Badge variant="accent">{check.framework_code}</Badge>
              <Badge variant={riskBadgeVariant(risk.level)} className="capitalize">
                {risk.level} severity
              </Badge>
              <StatusPill
                status={
                  check.approval
                    ? check.approval.decision === 'approved'
                      ? 'pass'
                      : 'fail'
                    : 'pending'
                }
                label={
                  check.approval
                    ? `REVIEW: ${check.approval.decision.toUpperCase()}`
                    : 'PENDING SIGN-OFF'
                }
              />
            </div>

            <h3 className="font-display text-lg font-bold text-obsidian leading-snug">
              {check.control_title}
            </h3>

            <p className="text-xs text-obsidian/60 font-mono">
              Evaluated {formatDateTime(check.created_at)} · Check status:{' '}
              {check.status.toUpperCase()}
            </p>
          </div>

          {/* Risk Quantification Grid */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Risk Score &amp; Ownership
              </h4>
            </div>

            <div className="rounded-lg bg-pearl border border-obsidian/12 p-4 space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                <div className="rounded-md bg-surface border border-obsidian/10 p-2.5">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Risk Score
                  </span>
                  <span className="font-mono text-base font-bold text-obsidian">
                    {risk.score}
                  </span>
                </div>
                <div className="rounded-md bg-surface border border-obsidian/10 p-2.5">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Likelihood
                  </span>
                  <span className="font-mono text-base font-bold text-obsidian">
                    {Math.round(risk.likelihood * 100)}%
                  </span>
                </div>
                <div className="rounded-md bg-surface border border-obsidian/10 p-2.5">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Impact
                  </span>
                  <span className="font-mono text-base font-bold text-obsidian">
                    {Math.round(risk.impact * 100)}%
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block mb-0.5">
                    Assigned Owner
                  </span>
                  <span className="font-medium text-obsidian">{risk.owner}</span>
                </div>
                <div>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block mb-0.5">
                    Remediation Due Date
                  </span>
                  <span className="font-mono font-medium text-obsidian">
                    {risk.due_date ?? 'Not specified'}
                  </span>
                </div>
              </div>

              <div className="pt-3 border-t border-obsidian/10 space-y-1.5">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Risk Rationale
                </span>
                <p className="text-xs sm:text-sm text-obsidian leading-relaxed">
                  {risk.rationale}
                </p>
              </div>
            </div>
          </div>

          {/* Associated Control & Finding */}
          <div className="space-y-3">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
              Associated Control &amp; Finding
            </h4>
            <div className="rounded-lg bg-pearl border border-obsidian/12 p-4 space-y-2.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono font-semibold text-obsidian">
                  {check.control_code} (Control #{check.control_id})
                </span>
                <Badge variant="neutral">{check.framework_code}</Badge>
              </div>
              <p className="font-medium text-obsidian">{check.control_title}</p>
              <div className="pt-2 border-t border-obsidian/10">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 block mb-1">
                  Check Evaluation Finding
                </span>
                <p className="text-obsidian/85 leading-relaxed">
                  {check.reason || 'No check failure detail recorded.'}
                </p>
              </div>
            </div>
          </div>

          {/* Related Evidence */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <FileCode2 className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Related Evidence
              </h4>
            </div>

            {check.evidence_id === null ? (
              <p className="text-xs text-obsidian/65 rounded-md bg-pearl border border-obsidian/10 px-3 py-2.5">
                No evidence artifact reference was attached to this check.
              </p>
            ) : evidenceLoading ? (
              <LoadingIndicator
                size="sm"
                label="Loading related evidence artifact..."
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
                        SHA-256 Content Hash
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
        </div>
      )}
    </SlideOverDrawer>
  )
}
