import { AlertTriangle } from 'lucide-react'
import type { RiskBreakdown } from '../types'

interface RiskBarsProps {
  breakdown: RiskBreakdown
}

interface RiskRowSpec {
  key: keyof RiskBreakdown
  label: string
  color: string
}

const RISK_ROWS: RiskRowSpec[] = [
  { key: 'critical', label: 'Critical', color: '#dc2626' },
  { key: 'high', label: 'High', color: '#ea580c' },
  { key: 'medium', label: 'Medium', color: '#d97706' },
  { key: 'low', label: 'Low', color: '#16a34a' },
]

export default function RiskBars({ breakdown }: RiskBarsProps) {
  const maxCount = Math.max(
    breakdown.critical,
    breakdown.high,
    breakdown.medium,
    breakdown.low,
    1
  )

  return (
    <section className="bg-paper rounded-lg shadow-sm p-6 border border-edge flex flex-col justify-between">
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-sm font-semibold text-muted uppercase tracking-wide">
          Risk Breakdown
        </h2>
        <AlertTriangle className="w-4 h-4 text-amber" />
      </div>

      <div className="space-y-4 my-auto">
        {RISK_ROWS.map(({ key, label, color }) => {
          const count = breakdown[key]
          const widthPct = count > 0 ? (count / maxCount) * 100 : 0
          return (
            <div key={key} className="flex items-center gap-3">
              <span className="text-sm font-medium text-navy w-20">{label}</span>
              <div className="flex-1 h-6 bg-cream rounded overflow-hidden">
                <svg
                  className="w-full h-6 block"
                  viewBox="0 0 100 24"
                  preserveAspectRatio="none"
                >
                  <rect
                    x={0}
                    y={0}
                    height={24}
                    width={widthPct}
                    rx={4}
                    fill={color}
                  />
                </svg>
              </div>
              <span className="text-sm font-bold text-navy w-8 text-right">
                {count}
              </span>
            </div>
          )
        })}
      </div>
    </section>
  )
}
