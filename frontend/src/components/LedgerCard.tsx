import { useState } from 'react'
import { Check, Copy, ShieldCheck } from 'lucide-react'
import type { LedgerInfo } from '../types'
import { Button, Card, CardHeader, EmptyState, Skeleton, StatusPill } from './ui'

interface LedgerCardProps {
  ledger: LedgerInfo
  loading?: boolean
}

export default function LedgerCard({
  ledger,
  loading = false,
}: LedgerCardProps) {
  const [copied, setCopied] = useState(false)

  if (loading) {
    return (
      <Card className="h-full space-y-4">
        <Skeleton variant="text" className="w-32" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-16 w-full" />
        <Skeleton variant="text" className="w-40" />
      </Card>
    )
  }

  const rootHash = ledger.merkle_root?.trim() ?? ''
  const previewRoot = rootHash
    ? rootHash.length > 24
      ? `${rootHash.slice(0, 12)}...${rootHash.slice(-10)}`
      : rootHash
    : '—'

  async function handleCopyRoot() {
    if (!rootHash || !navigator.clipboard?.writeText) {
      return
    }
    try {
      await navigator.clipboard.writeText(rootHash)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      // Clipboard API may be unavailable in restricted contexts.
    }
  }

  return (
    <Card className="flex flex-col justify-between h-full">
      <CardHeader
        title="Evidence Ledger"
        subtitle="Append-only hash-chained integrity summary."
        icon={<ShieldCheck className="w-4 h-4" />}
        action={
          ledger.verification_ok ? (
            <StatusPill status="verified" label="LEDGER INTACT" />
          ) : (
            <StatusPill status="tampered" label="TAMPER DETECTED" />
          )
        }
      />

      {ledger.entry_count === 0 ? (
        <EmptyState
          icon={<ShieldCheck className="w-5 h-5" />}
          title="No ledger entries sealed yet"
          description="Entries are sealed automatically with SHA-256 and Merkle proofs when checks are evaluated or approved."
          className="my-auto py-7"
        />
      ) : (
        <div className="space-y-4 my-auto">
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
                Sealed Entries
              </p>
              <p className="font-display text-2xl font-bold text-obsidian tabular-nums mt-1">
                {ledger.entry_count}
              </p>
            </div>
            <div className="rounded-md bg-pearl border border-obsidian/10 p-3">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
                Chain State
              </p>
              <p className="text-sm font-bold text-obsidian mt-2">
                {ledger.verification_ok ? 'Clean Chain' : 'Mismatch Found'}
              </p>
            </div>
          </div>

          <div className="rounded-md bg-obsidian text-surface p-3.5 space-y-2 border border-obsidian">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cream/85">
                Merkle Root
              </span>
              {rootHash && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => void handleCopyRoot()}
                  aria-label="Copy Merkle root"
                  className="text-surface/80 hover:text-surface hover:bg-surface/10 px-2 py-1 h-auto text-[11px]"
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
            <p
              className="text-xs font-mono text-surface break-all select-all"
              title={rootHash || 'Empty ledger'}
            >
              {previewRoot}
            </p>
          </div>

          {ledger.errors && ledger.errors.length > 0 && (
            <div className="pt-2 border-t border-obsidian/15 space-y-1.5">
              {ledger.errors.map((err) => (
                <p
                  key={`${err.seq}-${err.reason}`}
                  className="text-xs font-medium text-obsidian bg-cream px-3 py-2 rounded-md border border-obsidian/25"
                >
                  Seq {err.seq}: {err.reason}
                </p>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="pt-3 mt-4 border-t border-obsidian/10 flex items-center justify-between text-xs text-obsidian/60">
        <span>Cryptographic proof: SHA-256 + MMR</span>
        <span className="font-mono text-obsidian/75">JSONL</span>
      </div>
    </Card>
  )
}
