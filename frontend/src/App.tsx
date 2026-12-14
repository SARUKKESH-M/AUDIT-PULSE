import { useEffect, useState } from 'react'
import { Loader2, LogOut, RefreshCw, ShieldCheck, User, XCircle } from 'lucide-react'
import {
  approveCheck,
  clearStoredDemoKey,
  collectEvidence,
  evaluateChecks,
  getChecks,
  getCurrentUser,
  getDashboard,
  getStoredDemoKey,
  logoutSession,
  setStoredDemoKey,
  UnauthorizedError,
  verifyDemoKey,
} from './api'
import CheckTable from './components/CheckTable'
import CollectPanel from './components/CollectPanel'
import DemoAccessScreen from './components/DemoAccessScreen'
import LedgerCard from './components/LedgerCard'
import RiskBars from './components/RiskBars'
import RunTable from './components/RunTable'
import TrustGauge from './components/TrustGauge'
import type { AuthSessionResponse, AuthUser, CheckItem, Dashboard } from './types'

function gradeBadgeClass(grade: string): string {
  if (grade === 'A') return 'bg-pass text-white'
  if (grade === 'B' || grade === 'C') return 'bg-amber text-white'
  if (grade === 'D') return 'bg-error text-white'
  return 'bg-fail text-white'
}

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean>(() =>
    Boolean(getStoredDemoKey())
  )
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null)
  const [authError, setAuthError] = useState<string | null>(null)
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [checks, setChecks] = useState<CheckItem[]>([])
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null)
  const [loading, setLoading] = useState<boolean>(() =>
    Boolean(getStoredDemoKey())
  )
  const [error, setError] = useState<string | null>(null)
  const [collectLoading, setCollectLoading] = useState(false)

  function handleUnauthorized(message?: string) {
    clearStoredDemoKey()
    setAuthenticated(false)
    setCurrentUser(null)
    setDashboard(null)
    setChecks([])
    setSelectedRunId(null)
    setError(null)
    setAuthError(
      message ??
        'Your session is invalid or expired. Please sign in again.'
    )
  }

  async function loadChecks(runId: string) {
    try {
      const items = await getChecks(runId)
      setChecks(items)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return
      }
      setError(err instanceof Error ? err.message : 'Failed to load checks')
    }
  }

  async function loadDashboard(preferredRunId?: string | null) {
    setLoading(true)
    try {
      const data = await getDashboard()
      setDashboard(data)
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

  async function handleUnlockDemoKey(candidateKey: string) {
    await verifyDemoKey(candidateKey)
    setStoredDemoKey(candidateKey)
    setCurrentUser({
      subject: 'demo',
      email: 'demo@auditpulse.local',
      name: 'Demo Key',
      picture: '',
      auth_type: 'demo_key',
    })
    setAuthError(null)
    setAuthenticated(true)
  }

  function handleGoogleSession(session: AuthSessionResponse) {
    setStoredDemoKey(session.access_token)
    setCurrentUser(session.user)
    setAuthError(null)
    setAuthenticated(true)
  }

  function handleLogout() {
    void logoutSession().catch(() => {
      // Session storage is always cleared even if backend logout fails.
    })
    clearStoredDemoKey()
    setAuthenticated(false)
    setCurrentUser(null)
    setDashboard(null)
    setChecks([])
    setSelectedRunId(null)
    setError(null)
    setAuthError(null)
  }

  async function handleRunSelect(runId: string) {
    setSelectedRunId(runId)
    await loadChecks(runId)
  }

  async function handleCollect(frameworkCode: string, repo: string) {
    setCollectLoading(true)
    setError(null)
    try {
      const result = await collectEvidence(repo, frameworkCode)
      await evaluateChecks(result.run_id)
      await loadDashboard(result.run_id)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return
      }
      setError(
        err instanceof Error ? err.message : 'Collect and evaluate failed'
      )
    } finally {
      setCollectLoading(false)
    }
  }

  async function handleApprove(
    checkId: number,
    approver: string,
    decision: 'approved' | 'rejected',
    comment: string
  ) {
    setError(null)
    try {
      await approveCheck(checkId, approver, decision, comment)
      if (selectedRunId) {
        await loadChecks(selectedRunId)
      }
      await loadDashboard(selectedRunId)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        handleUnauthorized()
        return
      }
      setError(err instanceof Error ? err.message : 'Approval failed')
    }
  }

  if (!authenticated) {
    return (
      <DemoAccessScreen
        onUnlockDemoKey={handleUnlockDemoKey}
        onGoogleSession={handleGoogleSession}
        initialError={authError}
      />
    )
  }

  return (
    <div className="min-h-screen bg-cream text-navy">
      <header className="bg-paper border-b border-edge">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <ShieldCheck className="w-7 h-7 text-amber shrink-0" />
            <div>
              <h1 className="text-2xl font-bold text-navy leading-tight">
                AuditPulse
              </h1>
              <p className="text-sm text-muted">Continuous GRC</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {currentUser && (
              <span
                className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-edge bg-cream text-navy text-xs font-medium"
                title={currentUser.email}
              >
                <User className="w-3.5 h-3.5 text-amber" />
                {currentUser.auth_type === 'google'
                  ? currentUser.email
                  : 'Demo Key'}
              </span>
            )}
            <button
              type="button"
              onClick={() => void loadDashboard(selectedRunId)}
              disabled={loading}
              aria-label="Refresh dashboard"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-edge bg-cream text-navy text-xs font-semibold hover:border-amber disabled:opacity-50"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`}
              />
              Refresh
            </button>
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Log out"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-edge bg-cream text-navy text-xs font-semibold hover:border-fail hover:text-fail"
            >
              <LogOut className="w-3.5 h-3.5" />
              Log out
            </button>
            {dashboard && (
              <span
                className={`${gradeBadgeClass(
                  dashboard.trust_score.grade
                )} px-3 py-1 rounded-full text-sm font-bold`}
              >
                Trust {dashboard.trust_score.score.toFixed(1)} ·{' '}
                {dashboard.trust_score.grade}
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
        {error && (
          <div
            role="alert"
            className="bg-fail text-white px-4 py-3 rounded-lg shadow-sm flex items-center justify-between gap-4"
          >
            <div className="flex items-center gap-2 text-sm font-medium">
              <XCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
            <button
              type="button"
              onClick={() => setError(null)}
              className="text-xs font-semibold underline hover:opacity-80"
            >
              Dismiss
            </button>
          </div>
        )}

        {loading && !dashboard && (
          <div className="bg-paper rounded-lg shadow-sm p-8 border border-edge flex items-center justify-center gap-3 text-muted">
            <Loader2 className="w-5 h-5 animate-spin text-amber" />
            <span>Loading compliance posture...</span>
          </div>
        )}

        {dashboard?.status === 'cold_start' && (
          <div className="space-y-6">
            <div className="bg-paper rounded-lg shadow-sm p-6 border border-edge">
              <h2 className="text-xl font-bold text-navy mb-1">Get started</h2>
              <p className="text-sm text-muted">
                No evidence collected yet. Run your first audit below.
              </p>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <TrustGauge trustScore={dashboard.trust_score} />
              <LedgerCard ledger={dashboard.ledger} />
              <CollectPanel
                onCollect={handleCollect}
                loading={collectLoading}
              />
            </div>
          </div>
        )}

        {dashboard?.status === 'active' && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <TrustGauge trustScore={dashboard.trust_score} />
              <RiskBars breakdown={dashboard.risk_breakdown} />
              <LedgerCard ledger={dashboard.ledger} />
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2">
                <RunTable
                  runs={dashboard.runs}
                  selectedRunId={selectedRunId}
                  onSelect={handleRunSelect}
                />
              </div>
              <CollectPanel
                onCollect={handleCollect}
                loading={collectLoading}
              />
            </div>

            <CheckTable checks={checks} onApprove={handleApprove} />
          </>
        )}
      </main>
    </div>
  )
}
