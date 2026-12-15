import { useEffect, useState } from 'react'
import { Check, ChevronDown, ChevronRight, Copy, ShieldAlert } from 'lucide-react'
import { parseUtcTimestampMs } from '../api'
import type { LedgerEntry, LedgerErrorItem } from '../types'
import { Badge, Button, SlideOverDrawer, StatusPill } from './ui'

interface LedgerEntryDrawerProps {
  entry: LedgerEntry | null
  entryErrors: LedgerErrorItem[]
  verified: boolean
  onClose: () => void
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
    second: '2-digit',
  }).format(new Date(ms))
}

function HashBlock({
  label,
  value,
  emptyLabel,
}: {
  label: string
  value: string
  emptyLabel?: string
}) {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    setCopied(false)
  }, [value])

  async function handleCopy() {
    if (!value || !navigator.clipboard?.writeText) return
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      // Clipboard unavailable
    }
  }

  return (
    <div className="rounded-md bg-obsidian text-surface p-3 space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-cream/85">
          {label}
        </span>
        {value && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => void handleCopy()}
            className="text-surface/80 hover:text-surface hover:bg-surface/10 px-2 py-0.5 h-auto text-[11px]"
            leftIcon={
              copied ? (
                <Check className="w-3 h-3 text-cream" />
              ) : (
                <Copy className="w-3 h-3" />
              )
            }
          >
            {copied ? 'Copied' : 'Copy'}
          </Button>
        )}
      </div>
      <p className="text-[11px] font-mono break-all text-surface/95">
        {value || emptyLabel || '—'}
      </p>
    </div>
  )
}

export default function LedgerEntryDrawer({
  entry,
  entryErrors,
  verified,
  onClose,
}: LedgerEntryDrawerProps) {
  const [rawExpanded, setRawExpanded] = useState(false)

  useEffect(() => {
    setRawExpanded(false)
  }, [entry?.seq])

  const hasError = entryErrors.length > 0

  return (
    <SlideOverDrawer
      open={Boolean(entry)}
      onClose={onClose}
      title={entry ? `Ledger Entry · Seq #${entry.seq}` : 'Ledger Entry'}
      subtitle={
        entry ? `${entry.payload_type} · ${entry.payload_id}` : undefined
      }
    >
      {entry && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2 pb-4 border-b border-obsidian/10">
            <Badge variant="obsidian" className="font-mono">
              Seq #{entry.seq}
            </Badge>
            <Badge variant="accent" className="font-mono">
              {entry.payload_type}
            </Badge>
            {verified && (
              <StatusPill
                status={hasError ? 'tampered' : 'verified'}
                label={hasError ? 'TAMPER ERROR' : 'VERIFIED'}
              />
            )}
          </div>

          {hasError && (
            <div className="rounded-md bg-cream border border-obsidian/25 p-3 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-bold text-obsidian">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                <span>Integrity Error on Sequence #{entry.seq}</span>
              </div>
              {entryErrors.map((err) => (
                <p key={err.reason} className="text-xs text-obsidian/85">
                  {err.reason}
                </p>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 gap-2.5 text-xs">
            <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                Target Event ID (payload_id)
              </span>
              <span className="font-mono font-semibold text-obsidian break-all">
                {entry.payload_id}
              </span>
            </div>

            <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55 block">
                Recorded Timestamp
              </span>
              <span className="font-mono font-medium text-obsidian">
                {formatUtcOrLocal(entry.timestamp)} ({entry.timestamp})
              </span>
            </div>
          </div>

          <div className="space-y-2.5">
            <HashBlock label="Payload Hash (SHA-256)" value={entry.payload_hash} />
            <HashBlock label="Entry Leaf Hash" value={entry.leaf_hash} />
            <HashBlock
              label="Previous Leaf Hash"
              value={entry.prev_leaf_hash}
              emptyLabel="Genesis entry (no predecessor hash)"
            />
            <HashBlock label="Cumulative Merkle Root" value={entry.merkle_root} />
          </div>

          <div className="border-t border-obsidian/10 pt-4 space-y-2">
            <button
              type="button"
              onClick={() => setRawExpanded((prev) => !prev)}
              aria-expanded={rawExpanded}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-pearl border border-obsidian/15 text-xs font-semibold text-obsidian hover:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <span>Raw Entry Metadata JSON</span>
              {rawExpanded ? (
                <ChevronDown className="w-4 h-4 text-accent" />
              ) : (
                <ChevronRight className="w-4 h-4 text-obsidian/60" />
              )}
            </button>

            {rawExpanded && (
              <div className="space-y-1.5">
                <p className="text-[11px] text-obsidian/60">
                  The <code className="font-mono">GET /ledger</code> API
                  exposes public cryptographic metadata without the embedded
                  payload body.
                </p>
                <pre className="text-[11px] font-mono bg-obsidian text-surface rounded-md p-3.5 overflow-x-auto max-h-60">
                  {JSON.stringify(entry, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      )}
    </SlideOverDrawer>
  )
}
