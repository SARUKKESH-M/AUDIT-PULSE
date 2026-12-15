import { useEffect, useRef, useState } from 'react'
import {
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileCode2,
  GitMerge,
} from 'lucide-react'
import {
  getControlMappings,
  getEvidenceDetail,
  parseUtcTimestampMs,
  UnauthorizedError,
} from '../api'
import type { ControlMapping, EvidenceDetail } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  EmptyState,
  LoadingIndicator,
  SlideOverDrawer,
  StatusPill,
} from './ui'

interface EvidenceDetailDrawerProps {
  evidenceId: number | null
  onClose: () => void
  onUnauthorized: () => void
}

function formatUtcOrLocal(iso: string): string {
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

function statusToPill(status: string): 'pass' | 'fail' | 'error' {
  if (status === 'present') return 'pass'
  if (status === 'missing') return 'fail'
  return 'error'
}

export default function EvidenceDetailDrawer({
  evidenceId,
  onClose,
  onUnauthorized,
}: EvidenceDetailDrawerProps) {
  const [detail, setDetail] = useState<EvidenceDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [mappings, setMappings] = useState<ControlMapping[]>([])
  const [mappingsLoading, setMappingsLoading] = useState(false)
  const [mappingsError, setMappingsError] = useState<string | null>(null)

  const [copiedHash, setCopiedHash] = useState(false)
  const [rawExpanded, setRawExpanded] = useState(false)

  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  useEffect(() => {
    setCopiedHash(false)
    setRawExpanded(false)

    if (evidenceId === null) {
      setDetail(null)
      setError(null)
      setMappings([])
      setMappingsError(null)
      return
    }

    let cancelled = false

    async function load(id: number) {
      setLoading(true)
      setError(null)
      setMappings([])
      setMappingsError(null)
      try {
        const record = await getEvidenceDetail(id)
        if (cancelled) return
        setDetail(record)

        setMappingsLoading(true)
        try {
          const controlMaps = await getControlMappings(record.control_id)
          if (!cancelled) setMappings(controlMaps)
        } catch (mapErr) {
          if (cancelled) return
          if (mapErr instanceof UnauthorizedError) {
            onUnauthorizedRef.current()
            return
          }
          setMappingsError(
            mapErr instanceof Error
              ? mapErr.message
              : 'Unable to load cross-framework traceability.'
          )
        } finally {
          if (!cancelled) setMappingsLoading(false)
        }
      } catch (err) {
        if (cancelled) return
        if (err instanceof UnauthorizedError) {
          onUnauthorizedRef.current()
          return
        }
        setDetail(null)
        setError(
          err instanceof Error
            ? err.message
            : `Unable to load evidence #${id}.`
        )
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void load(evidenceId)
    return () => {
      cancelled = true
    }
  }, [evidenceId])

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

  return (
    <SlideOverDrawer
      open={evidenceId !== null}
      onClose={onClose}
      title={
        evidenceId !== null
          ? `Evidence #${evidenceId}`
          : 'Evidence Artifact'
      }
      subtitle={
        detail
          ? `${detail.framework_code} · ${detail.control_code} · Run ${detail.run_id}`
          : undefined
      }
    >
      {loading ? (
        <div className="py-12 flex justify-center">
          <LoadingIndicator label="Loading evidence artifact..." />
        </div>
      ) : error ? (
        <AlertBanner tone="error" message={error} />
      ) : !detail ? (
        <EmptyState
          icon={<FileCode2 className="w-5 h-5" />}
          title="Evidence unavailable"
          description="Select an evidence artifact to inspect its proof details."
        />
      ) : (
        <div className="space-y-6">
          {/* Artifact Overview */}
          <div className="space-y-3 pb-4 border-b border-obsidian/10">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="neutral" className="font-mono">
                ID #{detail.id}
              </Badge>
              <Badge variant="accent" className="font-mono">
                {detail.spec_kind}
              </Badge>
              <StatusPill
                status={statusToPill(detail.status)}
                label={detail.status.toUpperCase()}
              />
            </div>

            <div className="grid grid-cols-1 gap-2.5 text-xs">
              <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                  Source
                </span>
                <span className="font-mono font-medium text-obsidian break-all">
                  {detail.source}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Audit Run
                  </span>
                  <span className="font-mono font-medium text-obsidian break-all">
                    {detail.run_id}
                  </span>
                </div>
                <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                    Collected
                  </span>
                  <span className="font-mono font-medium text-obsidian">
                    {formatUtcOrLocal(detail.collected_at)}
                  </span>
                </div>
              </div>

              <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block mb-1">
                  Collection Detail
                </span>
                <p className="text-xs sm:text-sm text-obsidian leading-relaxed">
                  {detail.detail || 'No detail message recorded.'}
                </p>
              </div>
            </div>
          </div>

          {/* Content Hash */}
          <div className="rounded-md bg-obsidian text-surface p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cream/85">
                SHA-256 Content Hash
              </span>
              {detail.content_hash && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => void handleCopyHash(detail.content_hash)}
                  aria-label="Copy content hash"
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
              )}
            </div>
            <p className="text-xs font-mono break-all text-surface">
              {detail.content_hash || 'No content hash computed'}
            </p>
          </div>

          {/* Control Traceability */}
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <GitMerge className="w-4 h-4 text-accent" />
              <h4 className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Control Traceability
              </h4>
            </div>

            <div className="rounded-md bg-pearl border border-obsidian/15 p-3.5 space-y-1.5">
              <div className="flex items-center gap-2">
                <Badge variant="obsidian" className="font-mono">
                  Primary Control
                </Badge>
                <Badge variant="accent" className="font-mono">
                  {detail.framework_code}
                </Badge>
                <span className="font-mono text-xs font-bold text-obsidian">
                  {detail.control_code}
                </span>
              </div>
              <p className="text-xs font-semibold text-obsidian">
                {detail.control_title}
              </p>
            </div>

            {mappingsLoading ? (
              <LoadingIndicator
                size="sm"
                label="Loading cross-framework traceability..."
              />
            ) : mappingsError ? (
              <AlertBanner tone="error" message={mappingsError} />
            ) : mappings.length === 0 ? (
              <p className="text-xs text-obsidian/60 px-1">
                No cross-framework control mappings linked to {detail.control_code}.
              </p>
            ) : (
              <div className="space-y-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
                  Satisfies Equivalent Controls ({mappings.length})
                </p>
                {mappings.map((m) => (
                  <div
                    key={m.mapping_id}
                    className="rounded-md bg-surface border border-obsidian/12 p-3 space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <Badge variant="neutral">{m.other_framework_code}</Badge>
                        <span className="font-mono text-xs font-bold text-obsidian">
                          {m.other_control_code}
                        </span>
                      </div>
                      <Badge variant="success" className="font-mono">
                        {Math.round(m.similarity * 100)}% match
                      </Badge>
                    </div>
                    <p className="text-xs font-medium text-obsidian">
                      {m.other_control_title}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Expandable Raw Evidence JSON */}
          <div className="border-t border-obsidian/10 pt-4">
            <button
              type="button"
              onClick={() => setRawExpanded((prev) => !prev)}
              aria-expanded={rawExpanded}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-pearl border border-obsidian/15 text-xs font-semibold text-obsidian hover:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <span>Raw Evidence JSON</span>
              {rawExpanded ? (
                <ChevronDown className="w-4 h-4 text-accent" />
              ) : (
                <ChevronRight className="w-4 h-4 text-obsidian/60" />
              )}
            </button>

            {rawExpanded && (
              <pre className="mt-2 text-[11px] font-mono bg-obsidian text-surface rounded-md p-3.5 overflow-x-auto max-h-60">
                {JSON.stringify(detail.raw ?? {}, null, 2)}
              </pre>
            )}
          </div>
        </div>
      )}
    </SlideOverDrawer>
  )
}
