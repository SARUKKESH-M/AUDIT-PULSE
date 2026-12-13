import { GitBranch } from 'lucide-react'
import type { RunHistoryItem } from '../types'

interface RunTableProps {
  runs: RunHistoryItem[]
  selectedRunId: string | null
  onSelect: (runId: string) => void
}

function formatIsoTimestamp(iso: string): string {
  return iso.slice(0, 16).replace('T', ' ')
}

function complianceColorClass(pct: number): string {
  if (pct >= 70) return 'text-pass font-semibold'
  if (pct >= 40) return 'text-amber font-semibold'
  return 'text-fail font-semibold'
}

export default function RunTable({
  runs,
  selectedRunId,
  onSelect,
}: RunTableProps) {
  return (
    <section className="bg-paper rounded-lg shadow-sm p-6 border border-edge">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-sm font-semibold text-muted uppercase tracking-wide">
          Run History
        </h2>
        <GitBranch className="w-4 h-4 text-amber" />
      </div>

      {runs.length === 0 ? (
        <p className="text-sm text-muted py-6 text-center">
          No runs yet. Collect evidence to begin.
        </p>
      ) : (
        <div className="overflow-x-auto max-h-72 overflow-y-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="table-sticky-header border-b border-edge text-xs text-muted uppercase">
                <th className="py-2.5 pr-4 font-semibold">Framework</th>
                <th className="py-2.5 pr-4 font-semibold">Collected</th>
                <th className="py-2.5 pr-4 font-semibold">Controls</th>
                <th className="py-2.5 pr-4 font-semibold">Compliance</th>
                <th className="py-2.5 pr-4 font-semibold">Pending</th>
                <th className="py-2.5 font-semibold" />
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const isSelected = run.run_id === selectedRunId
                return (
                  <tr
                    key={run.run_id}
                    onClick={() => onSelect(run.run_id)}
                    className={`border-b border-edge cursor-pointer transition-colors ${
                      isSelected
                        ? 'bg-amber/5 ring-1 ring-inset ring-amber'
                        : 'odd:bg-cream even:bg-paper hover:bg-amber/5'
                    }`}
                  >
                    <td className="py-2.5 pr-4">
                      <span className="bg-navy/10 text-navy px-2 py-0.5 rounded text-xs font-medium">
                        {run.framework_code}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 text-sm text-muted font-mono">
                      {formatIsoTimestamp(run.collected_at)}
                    </td>
                    <td className="py-2.5 pr-4 text-sm text-navy">
                      {run.passed}/{run.total}
                    </td>
                    <td
                      className={`py-2.5 pr-4 text-sm ${complianceColorClass(
                        run.compliance_pct
                      )}`}
                    >
                      {run.compliance_pct.toFixed(1)}%
                    </td>
                    <td
                      className={`py-2.5 pr-4 text-sm ${
                        run.pending_approvals > 0
                          ? 'text-fail font-bold'
                          : 'text-muted'
                      }`}
                    >
                      {run.pending_approvals}
                    </td>
                    <td className="py-2.5 text-right text-xs font-medium text-amber">
                      {isSelected ? 'Selected' : 'View'}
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
