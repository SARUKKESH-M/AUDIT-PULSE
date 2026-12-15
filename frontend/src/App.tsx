import { useEffect, useState } from 'react'
import { ArrowLeft, ShieldCheck, User } from 'lucide-react'
import {
  approveCheck,
  clearStoredSessionToken,
  collectEvidence,
  evaluateChecks,
  getChecks,
  getCurrentUser,
  getDashboard,
  getStoredSessionToken,
  logoutSession,
  setStoredSessionToken,
  UnauthorizedError,
} from './api'
import AuditsChecksView from './components/AuditsChecksView'
import CheckTable from './components/CheckTable'
import CollectPanel from './components/CollectPanel'
import ControlMappingsView from './components/ControlMappingsView'
import DemoAccessScreen from './components/DemoAccessScreen'
import EvidenceCenterView from './components/EvidenceCenterView'
import EvidenceLedgerView from './components/EvidenceLedgerView'
import FrameworksView from './components/FrameworksView'
import KpiSummaryStrip from './components/KpiSummaryStrip'
import LedgerCard from './components/LedgerCard'
import OverviewHeader from './components/OverviewHeader'
import RiskBars from './components/RiskBars'
import RunTable from './components/RunTable'
import TrustGauge from './components/TrustGauge'
import AppShell from './components/layout/AppShell'
import ApprovalsView from './components/ApprovalsView'
import ReportsView from './components/ReportsView'
import RiskManagementView from './components/RiskManagementView'
import { NAV_ITEMS, type NavSectionKey } from './components/layout/navigation'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  LoadingIndicator,
  Skeleton,
  SlideOverDrawer,
  StatusPill,
  Toast,
  type ToastTone,
} from './components/ui'
import type {
  Approval,
  AuthSessionResponse,
  AuthUser,
  CheckItem,
  Dashboard,
} from './types'

interface ToastState {
  tone: ToastTone
  title: string
  message?: string
}

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean>(() =>
    Boolean(getStoredSessionToken())
  )
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null)
  const [authError, setAuthError] = useState<string | null>(null)
  const [activeSection, setActiveSection] = useState<NavSectionKey>('overview')
  const [mappingFocusControlId, setMappingFocusControlId] = useState<
    number | null
  >(null)
  const [quickRunOpen, setQuickRunOpen] = useState(false)
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [checks, setChecks] = useState<CheckItem[]>([])
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null)
  const [loading, setLoading] = useState<boolean>(() =>
    Boolean(getStoredSessionToken())
  )
  const [checksLoading, setChecksLoading] = useState(false)
  const [lastRefreshedAt, setLastRefreshedAt] = useState<Date | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [collectError, setCollectError] = useState<string | null>(null)
  const [lastRunFeedback, setLastRunFeedback] = useState<string | null>(null)
  const [toast, setToast] = useState<ToastState | null>(null)
  const [collectLoading, setCollectLoading] = useState(false)
  const [refreshTick, setRefreshTick] = useState(0)

  function handleUnauthorized(message?: string) {
    clearStoredSessionToken()
    setAuthenticated(false)
    setCurrentUser(null)
    setActiveSection('overview')
    setQuickRunOpen(false)
    setDashboard(null)
    setChecks([])
    setSelectedRunId(null)
    setLastRefreshedAt(null)
    setError(null)
    setCollectError(null)
    setLastRunFeedback(null)
    setToast(null)
    setAuthError(
      message ?? 'Your session is invalid or expired. Please sign in again.'
    )
  }

  async function loadChecks(runId: string) {
    setChecksLoading(true)
    try {
      const items = await getChecks(runId)
      setChecks(items)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return
      }
      setError(err instanceof Error ? err.message : 'Failed to load checks')
    } finally {
      setChecksLoading(false)
    }
  }

  async function loadDashboard(
    preferredRunId?: string | null,
    options?: { notifyOnComplete?: boolean }
  ) {
    setLoading(true)
    try {
      const data = await getDashboard()
      setDashboard(data)
      setLastRefreshedAt(new Date())
      setError(null)
      const targetRunId =
        preferredRunId ?? data.most_recent_run?.run_id ?? null
      if (targetRunId) {
        setSelectedRunId(targetRunId)
        await loadChecks(targetRunId)
      } else {
        setSelectedRunId(null)
        setChecks([])
      }
      if (options?.notifyOnComplete) {
        setToast({
          tone: 'info',
          title: 'Posture synchronized',
          message:
            'Compliance posture and active workspace data are up to date.',
        })
      }
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return
      }
      setError(
        err instanceof Error ? err.message : 'Failed to load dashboard'
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (!authenticated) {
      setLoading(false)
      return
    }

    let cancelled = false
    async function restoreAndLoad() {
      if (!currentUser) {
        try {
          const user = await getCurrentUser()
          if (cancelled) return
          setCurrentUser(user)
        } catch (err) {
          if (cancelled) return
          if (err instanceof UnauthorizedError) {
            handleUnauthorized()
            return
          }
        }
      }
      if (!cancelled) {
        await loadDashboard()
      }
    }

    void restoreAndLoad()
    return () => {
      cancelled = true
    }
  }, [authenticated])

  function handleGoogleSession(session: AuthSessionResponse) {
    setStoredSessionToken(session.access_token)
    setCurrentUser(session.user)
    setAuthError(null)
    setActiveSection('overview')
    setAuthenticated(true)
  }

  function handleGlobalRefresh() {
    void loadDashboard(selectedRunId, { notifyOnComplete: true })
    setRefreshTick((t) => t + 1)
  }

  function handleLogout() {
    void logoutSession().catch(() => {
      // Session storage is always cleared even if backend logout fails.
    })
    clearStoredSessionToken()
    setAuthenticated(false)
    setCurrentUser(null)
    setActiveSection('overview')
    setQuickRunOpen(false)
    setDashboard(null)
    setChecks([])
    setSelectedRunId(null)
    setLastRefreshedAt(null)
    setError(null)
    setCollectError(null)
    setLastRunFeedback(null)
    setToast(null)
    setAuthError(null)
  }

  async function handleRunSelect(runId: string) {
    setSelectedRunId(runId)
    await loadChecks(runId)
    const matched = dashboard?.runs.find((r) => r.run_id === runId)
    setToast({
      tone: 'info',
      title: 'Run selected',
      message: matched
        ? `Viewing ${matched.framework_code} (${matched.passed}/${matched.total} passed).`
        : `Loaded checks for run ${runId}.`,
    })
  }

  async function handleCollect(frameworkCode: string, repo: string) {
    setCollectLoading(true)
    setError(null)
    setCollectError(null)
    try {
      const result = await collectEvidence(repo, frameworkCode)
      const evalResult = await evaluateChecks(result.run_id)
      await loadDashboard(result.run_id)
      setQuickRunOpen(false)
      if (activeSection !== 'audits') {
        setActiveSection('overview')
      }
      const summaryMsg = `${frameworkCode} on ${repo}: ${evalResult.passed}/${evalResult.total_checks} passed.`
      setLastRunFeedback(summaryMsg)
      setToast({
        tone: 'success',
        title: 'Audit run complete',
        message: summaryMsg,
      })
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return
      }
      const message =
        err instanceof Error ? err.message : 'Collect and evaluate failed'
      setCollectError(message)
      setError(message)
    } finally {
      setCollectLoading(false)
    }
  }

  async function executeApproval(
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ): Promise<Approval | null> {
    setError(null)
    try {
      const recorded = await approveCheck(checkId, approver, decision, comment)
      if (selectedRunId) {
        await loadChecks(selectedRunId)
      }
      await loadDashboard(selectedRunId)
      setToast({
        tone: decision === 'approved' ? 'success' : 'info',
        title: `Check ${decision}`,
        message: `Decision recorded by ${approver} in the evidence ledger.`,
      })
      return recorded
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return null
      }
      throw err
    }
  }

  async function handleApprove(
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) {
    try {
      await executeApproval(checkId, approver, decision, comment)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval failed')
    }
  }

  if (!authenticated) {
    return (
      <DemoAccessScreen
        onGoogleSession={handleGoogleSession}
        initialError={authError}
      />
    )
  }

  const activeNavItem =
    NAV_ITEMS.find((item) => item.key === activeSection) ?? NAV_ITEMS[0]
  const selectedRun =
    dashboard?.runs.find((r) => r.run_id === selectedRunId) ?? null
  const selectedRunLabel = selectedRun
    ? `${selectedRun.framework_code} · ${selectedRun.passed}/${selectedRun.total}`
    : null
  const defaultApprover =
    currentUser?.email || currentUser?.name || 'reviewer'

  return (
    <AppShell
      activeSection={activeSection}
      onSelectSection={setActiveSection}
      dashboard={dashboard}
      currentUser={currentUser}
      refreshLoading={loading}
      onQuickRunAudit={() => setQuickRunOpen(true)}
      onRefresh={handleGlobalRefresh}
      onLogout={handleLogout}
    >
      {error && (
        <AlertBanner
          tone="error"
          message={error}
          onDismiss={() => setError(null)}
        />
      )}

      {toast && (
        <Toast
          tone={toast.tone}
          title={toast.title}
          message={toast.message}
          onDismiss={() => setToast(null)}
        />
      )}

      {activeSection === 'settings' ? (
        <Card>
          <CardHeader
            title="Account & Session Profile"
            subtitle="Verified Google Sign-In session details for this browser tab."
            icon={<User className="w-4 h-4" />}
            action={<StatusPill status="active" label="GOOGLE SESSION" />}
          />
          {currentUser ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="rounded-md bg-pearl border border-obsidian/10 p-4 space-y-1">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
                  Authenticated Name
                </p>
                <p className="text-sm font-semibold text-obsidian">
                  {currentUser.name || 'Google Account User'}
                </p>
              </div>
              <div className="rounded-md bg-pearl border border-obsidian/10 p-4 space-y-1">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
                  Auth Provider
                </p>
                <Badge variant="success">{currentUser.auth_type}</Badge>
              </div>
              <div className="rounded-md bg-pearl border border-obsidian/10 p-4 space-y-1 md:col-span-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55">
                  Token Storage Policy
                </p>
                <p className="text-xs text-obsidian/75 leading-relaxed">
                  Short-lived HMAC-SHA256 session token stored in{' '}
                  <code className="font-mono bg-cream px-1 py-0.5 rounded-sm">
                    sessionStorage
                  </code>{' '}
                  only. Logging out immediately revokes the backing server
                  session.
                </p>
              </div>
            </div>
          ) : (
            <LoadingIndicator label="Loading account profile..." />
          )}
        </Card>
      ) : activeSection === 'audits' ? (
        <AuditsChecksView
          runs={dashboard?.runs ?? []}
          selectedRunId={selectedRunId}
          checks={checks}
          checksLoading={checksLoading || (loading && !dashboard)}
          currentUser={currentUser}
          onSelectRun={handleRunSelect}
          onRunAudit={() => setQuickRunOpen(true)}
          onApprove={handleApprove}
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection === 'frameworks' ? (
        <FrameworksView
          refreshSignal={refreshTick}
          onUnauthorized={() => handleUnauthorized()}
          onOpenMappingForControl={(controlId) => {
            setMappingFocusControlId(controlId)
            setActiveSection('mappings')
          }}
        />
      ) : activeSection === 'mappings' ? (
        <ControlMappingsView
          initialControlId={mappingFocusControlId}
          refreshSignal={refreshTick}
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection === 'evidence' ? (
        <EvidenceCenterView
          refreshSignal={refreshTick}
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection === 'ledger' ? (
        <EvidenceLedgerView
          refreshSignal={refreshTick}
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection === 'risk' ? (
        <RiskManagementView
          runs={dashboard?.runs ?? []}
          refreshSignal={refreshTick}
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection === 'approvals' ? (
        <ApprovalsView
          currentUser={currentUser}
          refreshSignal={refreshTick}
          onSubmitApproval={executeApproval}
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection === 'reports' ? (
        <ReportsView
          dashboard={dashboard}
          runs={dashboard?.runs ?? []}
          selectedRunId={selectedRunId}
          dashboardLoading={loading}
          onSelectRun={handleRunSelect}
          onReloadDashboard={() =>
            loadDashboard(selectedRunId, { notifyOnComplete: true })
          }
          onUnauthorized={() => handleUnauthorized()}
        />
      ) : activeSection !== 'overview' ? (
        <Card>
          <CardHeader
            title={activeNavItem.label}
            subtitle={activeNavItem.description}
            icon={<ShieldCheck className="w-4 h-4" />}
            action={<StatusPill status="planned" label="SCHEDULED IN UI-04" />}
          />
          <EmptyState
            icon={<activeNavItem.icon className="w-5 h-5" />}
            title={`${activeNavItem.label} workspace view`}
            description="This dedicated section shell is wired into the AuditPulse navigation architecture and will connect to live endpoints in UI-04. All currently implemented posture workflows remain available on Overview."
            action={
              <Button
                variant="primary"
                size="sm"
                leftIcon={<ArrowLeft className="w-3.5 h-3.5" />}
                onClick={() => setActiveSection('overview')}
              >
                Back to Overview
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          <OverviewHeader
            dashboard={dashboard}
            lastRefreshedAt={lastRefreshedAt}
            loading={loading}
            onRefresh={() =>
              void loadDashboard(selectedRunId, { notifyOnComplete: true })
            }
            onRunAudit={() => setQuickRunOpen(true)}
          />

          <KpiSummaryStrip dashboard={dashboard} loading={loading} />

          {loading && !dashboard && (
            <div className="space-y-6">
              <Card className="flex items-center justify-center py-6">
                <LoadingIndicator label="Loading compliance posture..." />
              </Card>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                <Skeleton className="h-72 w-full" />
                <Skeleton className="h-72 w-full" />
                <Skeleton className="h-72 w-full" />
              </div>
            </div>
          )}

          {dashboard?.status === 'cold_start' && (
            <div className="space-y-6">
              <Card tone="cream">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                  <div>
                    <h2 className="font-display text-xl font-bold text-obsidian mb-1">
                      Get started
                    </h2>
                    <p className="text-sm text-obsidian/75">
                      No evidence collected yet. Run your first audit below.
                    </p>
                  </div>
                  <StatusPill status="pending" label="AWAITING FIRST RUN" />
                </div>
              </Card>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                <TrustGauge trustScore={dashboard.trust_score} />
                <LedgerCard ledger={dashboard.ledger} />
                <CollectPanel
                  onCollect={handleCollect}
                  loading={collectLoading}
                  error={collectError}
                  lastRunFeedback={lastRunFeedback}
                />
              </div>
            </div>
          )}

          {dashboard?.status === 'active' && (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
                <TrustGauge
                  trustScore={dashboard.trust_score}
                  loading={loading && !dashboard}
                />
                <RiskBars
                  breakdown={dashboard.risk_breakdown}
                  loading={loading && !dashboard}
                />
                <LedgerCard
                  ledger={dashboard.ledger}
                  loading={loading && !dashboard}
                />
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                <div className="xl:col-span-2">
                  <RunTable
                    runs={dashboard.runs}
                    selectedRunId={selectedRunId}
                    onSelect={(runId) => void handleRunSelect(runId)}
                    loading={loading && !dashboard}
                  />
                </div>
                <CollectPanel
                  onCollect={handleCollect}
                  loading={collectLoading}
                  error={collectError}
                  lastRunFeedback={lastRunFeedback}
                />
              </div>

              <CheckTable
                checks={checks}
                onApprove={handleApprove}
                selectedRunLabel={selectedRunLabel}
                defaultApprover={defaultApprover}
                loading={checksLoading}
              />
            </>
          )}
        </>
      )}

      <SlideOverDrawer
        open={quickRunOpen}
        onClose={() => setQuickRunOpen(false)}
        title="Quick Run Audit"
        subtitle="Collect repository evidence and evaluate compliance posture."
      >
        <CollectPanel
          onCollect={handleCollect}
          loading={collectLoading}
          error={collectError}
          lastRunFeedback={lastRunFeedback}
        />
      </SlideOverDrawer>
    </AppShell>
  )
}
