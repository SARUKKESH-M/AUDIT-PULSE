import type { TrustScore } from '../types'

interface TrustGaugeProps {
  trustScore: TrustScore
}

const RADIUS = 80
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

const GRADE_HEX: Record<string, string> = {
  A: '#16a34a',
  B: '#0891b2',
  C: '#d97706',
  D: '#ea580c',
  F: '#dc2626',
}

const COMPONENT_LABELS: Array<{ key: string; label: string }> = [
  { key: 'compliance', label: 'Compliance' },
  { key: 'ledger', label: 'Ledger' },
  { key: 'approvals', label: 'Approvals' },
  { key: 'freshness', label: 'Freshness' },
]

export default function TrustGauge({ trustScore }: TrustGaugeProps) {
  const clampedScore = Math.max(0, Math.min(100, trustScore.score))
  const offset = (1 - clampedScore / 100) * CIRCUMFERENCE
  const gradeColor = GRADE_HEX[trustScore.grade] ?? '#dc2626'

  return (
    <section className="bg-paper rounded-lg shadow-sm p-6 border border-edge flex flex-col justify-between">
      <h2 className="text-sm font-semibold text-muted uppercase tracking-wide">
        Trust Score
      </h2>

      <div className="flex justify-center my-4">
        <svg
          viewBox="0 0 200 200"
          className="w-44 h-44"
          aria-label={`Trust score ${clampedScore} grade ${trustScore.grade}`}
        >
          <circle
            cx={100}
            cy={100}
            r={RADIUS}
            stroke="#e4e0d8"
            strokeWidth={12}
            fill="none"
          />
          <circle
            cx={100}
            cy={100}
            r={RADIUS}
            stroke={gradeColor}
            strokeWidth={12}
            fill="none"
            strokeLinecap="round"
            transform="rotate(-90 100 100)"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
          />
          <text
            x={100}
            y={105}
            fontSize={36}
            fontWeight="bold"
            fill="#1a2332"
            textAnchor="middle"
          >
            {clampedScore.toFixed(1)}
          </text>
          <text
            x={100}
            y={132}
            fontSize={20}
            fontWeight="bold"
            fill={gradeColor}
            textAnchor="middle"
          >
            {trustScore.grade}
          </text>
        </svg>
      </div>

      <div className="space-y-2.5">
        {COMPONENT_LABELS.map(({ key, label }) => {
          const comp = trustScore.components[key]
          const contribution = comp ? comp.contribution : 0
          const barWidth = Math.max(0, Math.min(100, contribution))
          return (
            <div key={key} className="flex items-center gap-3">
              <span className="text-xs text-muted w-20">{label}</span>
              <div className="flex-1 h-1.5 rounded-full bg-edge overflow-hidden">
                <svg
                  className="w-full h-1.5 block"
                  viewBox="0 0 100 6"
                  preserveAspectRatio="none"
                >
                  <rect
                    x={0}
                    y={0}
                    height={6}
                    width={barWidth}
                    rx={3}
                    fill={gradeColor}
                  />
                </svg>
              </div>
              <span className="text-xs font-medium text-muted w-10 text-right">
                {contribution.toFixed(1)}
              </span>
            </div>
          )
        })}
      </div>
    </section>
  )
}
