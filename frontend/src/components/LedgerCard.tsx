import { CheckCircle2, ShieldCheck, XCircle } from 'lucide-react'
import type { LedgerInfo } from '../types'

interface LedgerCardProps {
  ledger: LedgerInfo
}

export default function LedgerCard({ ledger }: LedgerCardProps) {
  const truncatedRoot = ledger.merkle_root
    ? `${ledger.merkle_root.slice(0, 16)}...`
    : '—'

  return (
    <section className="bg-paper rounded-lg shadow-sm p-6 border border-edge flex flex-col justify-between">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-sm font-semibold text-muted uppercase tracking-wide">
          Evidence Ledger
        </h2>
        <ShieldCheck className="w-4 h-4 text-amber" />
      </div>

      <div className="space-y-4 my-auto">
        <div className="flex items-baseline justify-between">
          <span className="text-sm text-muted">Entries</span>
          <span className="text-2xl font-bold text-navy">
            {ledger.entry_count}
          </span>
        </div>

        <div className="flex items-center justify-between">
          <span className="text-sm text-muted">Verification</span>
          {ledger.verification_ok ? (
            <span className="inline-flex items-center gap-1.5 bg-pass/10 text-pass px-2.5 py-1 rounded text-xs font-bold uppercase">
              <CheckCircle2 className="w-3.5 h-3.5" />
              LEDGER INTACT
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 bg-fail/10 text-fail px-2.5 py-1 rounded text-xs font-bold uppercase">
              <XCircle className="w-3.5 h-3.5" />
              TAMPER DETECTED
            </span>
          )}
        </div>

        <div className="flex items-center justify-between gap-4">
          <span className="text-sm text-muted shrink-0">Merkle Root</span>
          <span
            className="text-xs font-mono text-muted truncate"
            title={ledger.merkle_root || 'Empty ledger'}
          >
            {truncatedRoot}
          </span>
        </div>

        {ledger.errors && ledger.errors.length > 0 && (
          <div className="pt-2 border-t border-edge space-y-1">
            {ledger.errors.map((err) => (
              <p key={`${err.seq}-${err.reason}`} className="text-xs text-fail">
                Seq {err.seq}: {err.reason}
              </p>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
