import { useState } from 'react'
import { Check, Copy, ShieldAlert, ShieldCheck } from 'lucide-react'
import type { LedgerVerifyResponse } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  StatusPill,
} from './ui'

interface LedgerVerificationPanelProps {
  verification: LedgerVerifyResponse | null
  verifying: boolean
  verifyError: string | null
  onVerify: () => void
}

export default function LedgerVerificationPanel({
  verification,
  verifying,
  verifyError,
  onVerify,
}: LedgerVerificationPanelProps) {
  const [copiedRoot, setCopiedRoot] = useState(false)

  async function handleCopyRoot(root: string) {
    if (!root || !navigator.clipboard?.writeText) return
    try {
      await navigator.clipboard.writeText(root)
      setCopiedRoot(true)
      window.setTimeout(() => setCopiedRoot(false), 1800)
    } catch {
      // Clipboard unavailable
    }
  }

  return (
    <Card>
      <CardHeader
        title="Cryptographic Ledger Verification"
        subtitle="Execute live backend hash-chain and RFC 6962 Merkle root verification across all recorded entries."
        icon={
          verification && !verification.ok ? (
            <ShieldAlert className="w-4 h-4" />
          ) : (
            <ShieldCheck className="w-4 h-4" />
          )
        }
        action={
          <Button
            variant="primary"
            size="md"
            loading={verifying}
            disabled={verifying}
            onClick={onVerify}
            leftIcon={<ShieldCheck className="w-4 h-4" />}
          >
            {verifying ? 'Verifying...' : 'Verify Ledger'}
          </Button>
        }
      />

      {verifyError && (
        <AlertBanner
          tone="error"
          message={`Verification unavailable: ${verifyError}`}
          className="mb-4"
        />
      )}

      {!verification && !verifyError && (
        <div className="rounded-md bg-pearl border border-obsidian/10 px-4 py-3 text-xs sm:text-sm text-obsidian/70 flex flex-wrap items-center justify-between gap-3">
          <span>
            Click <strong>Verify Ledger</strong> to validate SHA-256 payload
            hashes, predecessor chain links, and Merkle tree roots against
            server storage.
          </span>
          <StatusPill status="pending" label="NOT YET RUN" />
        </div>
      )}

      {verification && (
        <div className="space-y-4">
          <div
            role="status"
            className={`rounded-lg p-4 border flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 ${
              verification.ok
                ? 'bg-deepgreen/10 border-deepgreen/30 text-deepgreen'
                : 'bg-obsidian text-surface border-obsidian'
            }`}
          >
            <div className="space-y-0.5">
              <div className="flex items-center gap-2">
                <StatusPill
                  status={verification.ok ? 'verified' : 'tampered'}
                  label={
                    verification.ok
                      ? 'VERIFICATION PASSED'
                      : 'VERIFICATION FAILED'
                  }
                />
                <Badge
                  variant={verification.ok ? 'success' : 'cream'}
                  className="font-mono"
                >
                  {verification.entry_count}{' '}
                  {verification.entry_count === 1 ? 'Entry' : 'Entries'}{' '}
                  Checked
                </Badge>
              </div>
              <p
                className={`text-xs pt-1 ${
                  verification.ok ? 'text-obsidian/80' : 'text-surface/85'
                }`}
              >
                {verification.ok
                  ? 'Every payload hash, predecessor link, and Merkle root matches server verification.'
                  : `${verification.errors.length} integrity violation(s) detected across the ledger chain.`}
              </p>
            </div>
          </div>

          <div className="rounded-md bg-obsidian text-surface p-3.5 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-cream/85">
                Verified Latest Merkle Root
              </span>
              {verification.latest_root && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => void handleCopyRoot(verification.latest_root)}
                  aria-label="Copy verified Merkle root"
                  className="text-surface/80 hover:text-surface hover:bg-surface/10 px-2 py-0.5 h-auto text-[11px]"
                  leftIcon={
                    copiedRoot ? (
                      <Check className="w-3 h-3 text-cream" />
                    ) : (
                      <Copy className="w-3 h-3" />
                    )
                  }
                >
                  {copiedRoot ? 'Copied' : 'Copy'}
                </Button>
              )}
            </div>
            <p className="text-xs font-mono break-all text-surface">
              {verification.latest_root || '—'}
            </p>
          </div>

          {!verification.ok && verification.errors.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-obsidian">
                Integrity Errors ({verification.errors.length})
              </p>
              <ul className="space-y-2">
                {verification.errors.map((err) => (
                  <li
                    key={`${err.seq}-${err.reason}`}
                    className="rounded-md bg-cream border border-obsidian/25 px-3.5 py-2.5 text-xs text-obsidian flex items-start gap-2.5"
                  >
                    <Badge variant="obsidian" className="font-mono shrink-0">
                      Seq #{err.seq}
                    </Badge>
                    <span className="font-medium leading-relaxed">
                      {err.reason}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
