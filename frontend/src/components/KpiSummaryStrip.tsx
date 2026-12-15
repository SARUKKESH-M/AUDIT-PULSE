import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Gauge,
  ShieldCheck,
} from 'lucide-react'
import type { Dashboard } from '../types'
import { Card, Skeleton, StatusPill, type StatusKind } from './ui'

interface KpiSummaryStripProps {
  dashboard: Dashboard | null
  loading: boolean
}

interface KpiCardSpec {
  key: string
  title: string
  value: string
  description: string
  statusKind: StatusKind
  statusLabel: string
  icon: typeof Gauge
}

export default function KpiSummaryStrip({
  dashboard,
  loading,
}: KpiSummaryStripProps) {
  if (loading && !dashboard) {
    return (
      <div
        aria-label="Loading KPI metrics"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4"
      >
        {[0, 1, 2, 3, 4].map((idx) => (
          <Card key={idx} padding="sm" className="space-y-3">
            <Skeleton variant="text" className="w-24" />
            <Skeleton className="h-8 w-20" />
            <Skeleton variant="text" className="w-32" />
          </Card>
        ))}
      </div>
    )
  }

  if (!dashboard) {
    return null
  }

  const isColdStart = dashboard.status === 'cold_start'
  const totalOpenRisks =
    dashboard.risk_breakdown.critical +
    dashboard.risk_breakdown.high +
    dashboard.risk_breakdown.medium +
    dashboard.risk_breakdown.low

  const trustGrade = dashboard.trust_score.grade
  const trustStatus: StatusKind =
    trustGrade === 'A'
      ? 'verified'
      : trustGrade === 'B'
      ? 'active'
      : trustGrade === 'C'
      ? 'pending'
      : 'fail'

  const compliancePct = dashboard.summary.avg_compliance
  const complianceStatus: StatusKind =
    isColdStart
      ? 'pending'
      : compliancePct >= 70
      ? 'pass'
      : compliancePct >= 40
      ? 'pending'
      : 'fail'

  const items: KpiCardSpec[] = [
    {
      key: 'trust',
      title: 'Trust Score',
      value: `${dashboard.trust_score.score.toFixed(1)}`,
      description: isColdStart
        ? 'Baseline ledger integrity only'
        : `Composite grade ${trustGrade} posture`,
      statusKind: trustStatus,
      statusLabel: `GRADE ${trustGrade}`,
      icon: Gauge,
    },
    {
      key: 'compliance',
      title: 'Compliance',
      value: isColdStart ? '—' : `${compliancePct.toFixed(1)}%`,
      description: isColdStart
        ? 'No evaluated runs yet'
        : `${dashboard.summary.total_runs} runs · ${dashboard.summary.total_checks} checks`,
      statusKind: complianceStatus,
      statusLabel: isColdStart
        ? 'NO RUNS'
        : compliancePct >= 70
        ? 'ON TRACK'
        : 'NEEDS ACTION',
      icon: CheckCircle2,
    },
    {
      key: 'risks',
      title: 'Open Risks',
      value: isColdStart ? '0' : `${totalOpenRisks}`,
      description: isColdStart
        ? 'Run audit to score findings'
        : `${dashboard.risk_breakdown.critical} Critical · ${dashboard.risk_breakdown.high} High`,
      statusKind:
        totalOpenRisks === 0
          ? 'pass'
          : dashboard.risk_breakdown.critical > 0
          ? 'fail'
          : 'pending',
      statusLabel:
        totalOpenRisks === 0
          ? 'CLEAR'
          : dashboard.risk_breakdown.critical > 0
          ? 'CRITICAL'
          : 'TRACKED',
      icon: AlertTriangle,
    },
    {
      key: 'approvals',
      title: 'Pending Approvals',
      value: `${dashboard.summary.pending_approvals}`,
      description:
        dashboard.summary.pending_approvals > 0
          ? 'Awaiting reviewer sign-off'
          : 'No unreviewed failures',
      statusKind:
        dashboard.summary.pending_approvals > 0 ? 'pending' : 'pass',
      statusLabel:
        dashboard.summary.pending_approvals > 0 ? 'REVIEW QUEUE' : 'ALL SIGNED',
      icon: Clock,
    },
    {
      key: 'ledger',
      title: 'Evidence Ledger',
      value: `${dashboard.ledger.entry_count}`,
      description: dashboard.ledger.verification_ok
        ? 'Hash chain & Merkle root verified'
        : 'Verification error flagged',
      statusKind: dashboard.ledger.verification_ok ? 'verified' : 'tampered',
      statusLabel: dashboard.ledger.verification_ok ? 'INTACT' : 'ALERT',
      icon: ShieldCheck,
    },
  ]

  return (
    <section
      aria-label="Key posture metrics"
      className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4"
    >
      {items.map((item) => {
        const Icon = item.icon
        return (
          <Card
            key={item.key}
            padding="sm"
            className="flex flex-col justify-between gap-3 transition-colors hover:border-accent/40"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/60">
                {item.title}
              </span>
              <span className="w-7 h-7 rounded-md bg-pearl border border-obsidian/10 flex items-center justify-center text-accent shrink-0">
                <Icon className="w-3.5 h-3.5" />
              </span>
            </div>

            <div className="flex items-baseline justify-between gap-2">
              <span className="font-display text-2xl sm:text-3xl font-bold text-obsidian tabular-nums">
                {item.value}
              </span>
              <StatusPill status={item.statusKind} label={item.statusLabel} />
            </div>

            <p className="text-xs text-obsidian/65 truncate" title={item.description}>
              {item.description}
            </p>
          </Card>
        )
      })}
    </section>
  )
}
