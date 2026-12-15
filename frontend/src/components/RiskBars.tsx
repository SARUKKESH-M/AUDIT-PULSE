import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import type { RiskBreakdown } from '../types'
import { Badge, Card, CardHeader, EmptyState, Skeleton } from './ui'

interface RiskBarsProps {
  breakdown: RiskBreakdown
  loading?: boolean
}

interface RiskRowSpec {
  key: keyof RiskBreakdown
  label: string
  barClass: string
  badgeVariant: 'obsidian' | 'accent' | 'cream' | 'success'
}

const RISK_ROWS: RiskRowSpec[] = [
  {
    key: 'critical',
    label: 'Critical',
    barClass: 'bg-obsidian',
    badgeVariant: 'obsidian',
  },
  {
    key: 'high',
    label: 'High',
    barClass: 'bg-accent',
    badgeVariant: 'accent',
  },
  {
    key: 'medium',
    label: 'Medium',
    barClass: 'bg-cream border border-obsidian/25',
    badgeVariant: 'cream',
  },
  {
    key: 'low',
    label: 'Low',
    barClass: 'bg-deepgreen',
    badgeVariant: 'success',
  },
]

export default function RiskBars({
  breakdown,
  loading = false,
}: RiskBarsProps) {
  if (loading) {
    return (
      <Card className="h-full space-y-5">
        <Skeleton variant="text" className="w-32" />
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
        <Skeleton className="h-8 w-full" />
      </Card>
    )
  }

  const total =
    breakdown.critical + breakdown.high + breakdown.medium + breakdown.low
  const maxCount = Math.max(
    breakdown.critical,
    breakdown.high,
    breakdown.medium,
    breakdown.low,
    1
  )

  return (
    <Card className="flex flex-col justify-between h-full">
      <CardHeader
        title="Risk Analytics"
        subtitle="Severity distribution across failed and errored compliance controls."
        icon={<AlertTriangle className="w-4 h-4" />}
        action={
          <Badge variant={total > 0 ? 'cream' : 'success'}>
            {total} {total === 1 ? 'Risk' : 'Risks'}
          </Badge>
        }
      />

      {total === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="w-5 h-5 text-deepgreen" />}
          title="Zero open risk findings"
          description="All evaluated controls currently pass with no open severity exposure."
          className="my-auto py-8"
        />
      ) : (
        <div className="space-y-4 my-auto">
          {RISK_ROWS.map(({ key, label, barClass, badgeVariant }) => {
            const count = breakdown[key]
            const barWidthPct = count > 0 ? (count / maxCount) * 100 : 0
            const sharePct = total > 0 ? Math.round((count / total) * 100) : 0

            return (
              <div key={key} className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <Badge variant={badgeVariant}>{label}</Badge>
                  <div className="flex items-baseline gap-2 font-mono tabular-nums">
                    <span className="text-xs text-obsidian/55">
                      {sharePct}%
                    </span>
                    <span className="text-sm font-bold text-obsidian w-6 text-right">
                      {count}
                    </span>
                  </div>
                </div>
                <div className="h-3.5 bg-pearl rounded-md overflow-hidden border border-obsidian/10">
                  {barWidthPct > 0 && (
                    <div
                      role="progressbar"
                      aria-label={`${label} risks`}
                      aria-valuenow={count}
                      aria-valuemin={0}
                      aria-valuemax={maxCount}
                      className={`h-full rounded-md transition-all duration-300 ${barClass}`}
                      style={{ width: `${barWidthPct}%` }}
                    />
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}

      <div className="pt-3 mt-4 border-t border-obsidian/10 flex items-center justify-between text-xs text-obsidian/60">
        <span>Risk scoring: likelihood × impact</span>
        <span className="font-mono font-semibold text-obsidian">
          {breakdown.critical}C / {breakdown.high}H / {breakdown.medium}M /{' '}
          {breakdown.low}L
        </span>
      </div>
    </Card>
  )
}
