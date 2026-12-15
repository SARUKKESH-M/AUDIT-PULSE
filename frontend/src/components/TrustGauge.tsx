import { ShieldCheck } from 'lucide-react'
import type { TrustScore } from '../types'
import { Badge, Card, CardHeader, Skeleton } from './ui'

interface TrustGaugeProps {
  trustScore: TrustScore
  loading?: boolean
}

const RADIUS = 80
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

const GRADE_HEX: Record<string, string> = {
  A: '#0F3D3A',
  B: '#8A2BE2',
  C: '#161616',
  D: '#161616',
  F: '#161616',
}

const GRADE_LABEL: Record<string, string> = {
  A: 'Audit Ready',
  B: 'Strong Posture',
  C: 'Moderate Risk',
  D: 'Remediation Needed',
  F: 'Critical Exposure',
}

const COMPONENT_LABELS: Array<{ key: string; label: string }> = [
  { key: 'compliance', label: 'Compliance' },
  { key: 'ledger', label: 'Ledger' },
  { key: 'approvals', label: 'Approvals' },
  { key: 'freshness', label: 'Freshness' },
]

export default function TrustGauge({
  trustScore,
  loading = false,
}: TrustGaugeProps) {
  if (loading) {
    return (
      <Card className="h-full space-y-4">
        <Skeleton variant="text" className="w-28" />
        <Skeleton variant="circle" className="w-40 h-40 mx-auto" />
        <div className="space-y-2.5">
          <Skeleton variant="text" className="w-full" />
          <Skeleton variant="text" className="w-full" />
          <Skeleton variant="text" className="w-full" />
          <Skeleton variant="text" className="w-full" />
        </div>
      </Card>
    )
  }

  const clampedScore = Math.max(0, Math.min(100, trustScore.score))
  const offset = (1 - clampedScore / 100) * CIRCUMFERENCE
  const gradeColor = GRADE_HEX[trustScore.grade] ?? '#161616'
  const gradeDescription = GRADE_LABEL[trustScore.grade] ?? 'Evaluated'

  return (
    <Card className="flex flex-col justify-between h-full">
      <CardHeader
        title="Trust Score"
        subtitle="Weighted posture index across controls, ledger, approvals, and recency."
        icon={<ShieldCheck className="w-4 h-4" />}
        action={
          <Badge
            variant={
              trustScore.grade === 'A'
                ? 'success'
                : trustScore.grade === 'B'
                ? 'accent'
                : trustScore.grade === 'C'
                ? 'cream'
                : 'obsidian'
            }
          >
            {gradeDescription}
          </Badge>
        }
      />

      <div className="flex flex-col items-center justify-center my-2">
        <svg
          viewBox="0 0 200 200"
          className="w-44 h-44 sm:w-48 sm:h-48"
          role="img"
          aria-label={`Trust score ${clampedScore.toFixed(1)} out of 100, grade ${trustScore.grade}`}
        >
          <circle
            cx={100}
            cy={100}
            r={RADIUS}
            stroke="#F2F1ED"
            strokeWidth={14}
            fill="none"
          />
          <circle
            cx={100}
            cy={100}
            r={RADIUS - 12}
            stroke="rgba(22, 22, 22, 0.08)"
            strokeWidth={1}
            fill="none"
          />
          <circle
            cx={100}
            cy={100}
            r={RADIUS}
            stroke={gradeColor}
            strokeWidth={14}
            fill="none"
            strokeLinecap="round"
            transform="rotate(-90 100 100)"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
            className="transition-all duration-500 ease-out"
          />
          <text
            x={100}
            y={98}
            fontSize={34}
            fontWeight="bold"
            fill="#161616"
            textAnchor="middle"
          >
            {clampedScore.toFixed(1)}
          </text>
          <text
            x={100}
            y={116}
            fontSize={10}
            fontWeight="600"
            fill="rgba(22, 22, 22, 0.55)"
            textAnchor="middle"
            letterSpacing={1.5}
          >
            OUT OF 100
          </text>
          <text
            x={100}
            y={142}
            fontSize={20}
            fontWeight="bold"
            fill={gradeColor}
            textAnchor="middle"
          >
            {trustScore.grade}
          </text>
        </svg>
      </div>

      <div className="space-y-3 pt-3 border-t border-obsidian/10">
        {COMPONENT_LABELS.map(({ key, label }) => {
          const comp = trustScore.components[key]
          const contribution = comp ? comp.contribution : 0
          const weightPct = comp ? Math.round(comp.weight * 100) : 0
          const maxPoints = weightPct > 0 ? weightPct : 100
          const relativeFill = Math.max(
            0,
            Math.min(100, (contribution / maxPoints) * 100)
          )
          const valuePct = comp ? Math.round(comp.value * 100) : 0

          return (
            <div key={key} className="space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-obsidian/80">
                  {label}{' '}
                  <span className="font-mono text-[11px] text-obsidian/50">
                    ({weightPct}%)
                  </span>
                </span>
                <span className="font-mono font-semibold text-obsidian tabular-nums">
                  {contribution.toFixed(1)}
                  <span className="text-obsidian/50 font-normal">
                    {' '}
                    · {valuePct}%
                  </span>
                </span>
              </div>
              <div className="h-2 rounded-full bg-pearl overflow-hidden border border-obsidian/10">
                <div
                  role="progressbar"
                  aria-label={`${label} contribution`}
                  aria-valuenow={Math.round(relativeFill)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="h-full rounded-full transition-all duration-300"
                  style={{
                    width: `${relativeFill}%`,
                    backgroundColor: gradeColor,
                  }}
                />
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}
