import { AlertTriangle, CheckCircle2 } from 'lucide-react'
import type { CheckItem } from '../types'
import { Badge, Card, CardHeader, EmptyState, Skeleton } from './ui'

interface RiskSummaryProps {
  riskChecks: CheckItem[]
  loading?: boolean
}

type RiskLevelKey = 'critical' | 'high' | 'medium' | 'low'

interface LevelMeta {
  key: RiskLevelKey
  label: string
  badgeVariant: 'obsidian' | 'accent' | 'cream' | 'success'
  barClass: string
  cardBorderClass: string
}

const LEVEL_SPECS: LevelMeta[] = [
  {
    key: 'critical',
    label: 'Critical',
    badgeVariant: 'obsidian',
    barClass: 'bg-obsidian',
    cardBorderClass: 'border-obsidian/20 bg-pearl',
  },
  {
    key: 'high',
    label: 'High',
    badgeVariant: 'accent',
    barClass: 'bg-accent',
    cardBorderClass: 'border-accent/25 bg-pearl',
  },
  {
    key: 'medium',
    label: 'Medium',
    badgeVariant: 'cream',
    barClass: 'bg-cream border border-obsidian/25',
    cardBorderClass: 'border-obsidian/12 bg-cream/35',
  },
  {
    key: 'low',
    label: 'Low',
    badgeVariant: 'success',
    barClass: 'bg-deepgreen',
    cardBorderClass: 'border-deepgreen/20 bg-pearl',
  },
]

export default function RiskSummary({
  riskChecks,
  loading = false,
}: RiskSummaryProps) {
  if (loading) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          {Array.from({ length: 5 }).map((_, idx) => (
            <Skeleton key={idx} className="h-24 w-full" />
          ))}
        </div>
        <Skeleton className="h-44 w-full" />
      </div>
    )
  }

  const counts: Record<RiskLevelKey, number> = {
    critical: 0,
    high: 0,
    medium: 0,
    low: 0,
  }

  for (const item of riskChecks) {
    const level = item.risk_score?.level
    if (level && level in counts) {
      counts[level] += 1
    }
  }

  const total = riskChecks.length
  const maxCount = Math.max(
    counts.critical,
    counts.high,
    counts.medium,
    counts.low,
    1
  )

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        <Card padding="sm" className="flex flex-col justify-between gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
            Total Risks
          </span>
          <div className="flex items-baseline justify-between gap-2">
            <span
              data-testid="risk-stat-total"
              className="font-display text-2xl font-bold text-obsidian tabular-nums"
            >
              {total}
            </span>
            <Badge variant={total > 0 ? 'neutral' : 'success'}>
              {total === 0 ? 'Clear' : 'Scored'}
            </Badge>
          </div>
        </Card>

        {LEVEL_SPECS.map((spec) => {
          const value = counts[spec.key]
          return (
            <div
              key={spec.key}
              className={`rounded-lg border p-4 shadow-card flex flex-col justify-between gap-2 bg-surface ${spec.cardBorderClass}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/65">
                  {spec.label} Risks
                </span>
                <Badge variant={spec.badgeVariant}>{spec.label}</Badge>
              </div>
              <div className="flex items-baseline justify-between gap-2">
                <span
                  data-testid={`risk-stat-${spec.key}`}
                  className="font-display text-2xl font-bold text-obsidian tabular-nums"
                >
                  {value}
                </span>
                <span className="text-xs font-mono text-obsidian/60 tabular-nums">
                  {total > 0 ? `${Math.round((value / total) * 100)}%` : '0%'}
                </span>
              </div>
            </div>
          )
        })}
      </div>

      <Card>
        <CardHeader
          title="Risk Severity Distribution"
          subtitle="Live distribution computed strictly from evaluated check risk scores in scope."
          icon={<AlertTriangle className="w-4 h-4" />}
          action={
            <Badge variant={total > 0 ? 'cream' : 'success'} className="font-mono">
              {total} {total === 1 ? 'Finding' : 'Findings'}
            </Badge>
          }
        />

        {total === 0 ? (
          <EmptyState
            icon={<CheckCircle2 className="w-5 h-5 text-deepgreen" />}
            title="No risk records in scope"
            description="No failed or errored checks with computed risk scores exist for the selected scope."
            className="py-6"
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {LEVEL_SPECS.map((spec) => {
              const count = counts[spec.key]
              const widthPct = count > 0 ? (count / maxCount) * 100 : 0
              const sharePct = Math.round((count / total) * 100)

              return (
                <div
                  key={spec.key}
                  className="rounded-md bg-pearl border border-obsidian/10 p-3 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant={spec.badgeVariant}>{spec.label}</Badge>
                    <div className="flex items-baseline gap-2 font-mono text-xs tabular-nums">
                      <span className="text-obsidian/60">{sharePct}%</span>
                      <span className="text-sm font-bold text-obsidian">
                        {count}
                      </span>
                    </div>
                  </div>
                  <div className="h-2.5 bg-surface rounded-md overflow-hidden border border-obsidian/10">
                    {widthPct > 0 && (
                      <div
                        role="progressbar"
                        aria-label={`${spec.label} risks distribution`}
                        aria-valuenow={count}
                        aria-valuemin={0}
                        aria-valuemax={maxCount}
                        className={`h-full rounded-md transition-all duration-300 ${spec.barClass}`}
                        style={{ width: `${widthPct}%` }}
                      />
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </Card>
    </div>
  )
}
