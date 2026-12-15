import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'
import type { CheckItem, ControlMapping, EvidenceDetail } from '../../types'

const DASHBOARD_FIXTURE = {
  status: 'active',
  message: null,
  trust_score: {
    score: 74.0,
    grade: 'B',
    components: {
      compliance: { weight: 0.4, value: 0.5, contribution: 20.0 },
      ledger: { weight: 0.3, value: 1.0, contribution: 30.0 },
      approvals: { weight: 0.2, value: 0.7, contribution: 14.0 },
      freshness: { weight: 0.1, value: 1.0, contribution: 10.0 },
    },
  },
  most_recent_run: {
    run_id: 'run-risk-1',
    framework_code: 'ISO27001',
    collected_at: '2026-12-14T16:00:00Z',
    total: 4,
    passed: 1,
    failed: 2,
    errors: 1,
    compliance_pct: 25.0,
    pending_approvals: 2,
  },
  summary: {
    total_runs: 2,
    total_checks: 5,
    avg_compliance: 40.0,
    critical_risks: 1,
    high_risks: 1,
    medium_risks: 1,
    low_risks: 0,
    pending_approvals: 2,
  },
  risk_breakdown: { critical: 1, high: 1, medium: 1, low: 0 },
  ledger: {
    entry_count: 10,
    verification_ok: true,
    merkle_root: '11223344556677889900aabbccddeeff',
    errors: [],
  },
  runs: [
    {
      run_id: 'run-risk-1',
      framework_code: 'ISO27001',
      collected_at: '2026-12-14T16:00:00Z',
      total: 4,
      passed: 1,
      failed: 2,
      errors: 1,
      compliance_pct: 25.0,
      pending_approvals: 2,
    },
    {
      run_id: 'run-risk-0',
      framework_code: 'DPDP2023',
      collected_at: '2026-12-13T16:00:00Z',
      total: 1,
      passed: 0,
      failed: 1,
      errors: 0,
      compliance_pct: 0.0,
      pending_approvals: 0,
    },
  ],
}

const EVIDENCE_LIST_FIXTURE: EvidenceDetail[] = [
  {
    id: 701,
    source: 'github:org/auditpulse',
    control_id: 21,
    control_code: 'A.5.15',
    control_title: 'Access Control & Branch Protection Policy Enforcement',
    framework_code: 'ISO27001',
    spec_kind: 'branch_protection',
    status: 'missing',
    content_hash: 'aaaa1111bbbb2222cccc3333dddd4444eeee5555ffff66667777888899990000',
    collected_at: '2026-12-14T16:00:00Z',
    raw: { branch: 'main', protected: false },
    detail: 'Main branch does not enforce required pull request reviews.',
    run_id: 'run-risk-1',
  },
  {
    id: 702,
    source: 'github:org/auditpulse',
    control_id: 22,
    control_code: 'DPDP-S8',
    control_title: 'Security Safeguards Against Personal Data Breaches',
    framework_code: 'DPDP2023',
    spec_kind: 'repo_file',
    status: 'missing',
    content_hash: 'bbbb2222cccc3333dddd4444eeee5555ffff66667777888899990000aaaa1111',
    collected_at: '2026-12-14T16:00:00Z',
    raw: { path: 'SECURITY.md', exists: false },
    detail: 'Security safeguard policy file was not located.',
    run_id: 'run-risk-1',
  },
]

const MAPPINGS_FIXTURE: ControlMapping[] = [
  {
    mapping_id: 88,
    this_control_id: 21,
    this_control_code: 'A.5.15',
    this_framework_code: 'ISO27001',
    other_control_id: 35,
    other_control_code: 'DPDP-S8',
    other_framework_code: 'DPDP2023',
    other_control_title: 'Security Safeguards Against Personal Data Breaches',
    similarity: 0.91,
    note: 'Access enforcement satisfies DPDP reasonable security safeguard.',
  },
]

function buildInitialChecks(): CheckItem[] {
  return [
    {
      id: 401,
      control_id: 20,
      control_code: 'A.5.1',
      control_title: 'Information Security Governance Policy',
      framework_code: 'ISO27001',
      evidence_id: null,
      status: 'pass',
      reason: 'Governance document verified.',
      run_id: 'run-risk-1',
      created_at: '2026-12-14T16:00:00Z',
      ledger_seq: 1,
      risk_score: null,
      approval: null,
    },
    {
      id: 402,
      control_id: 21,
      control_code: 'A.5.15',
      control_title: 'Access Control & Branch Protection Policy Enforcement',
      framework_code: 'ISO27001',
      evidence_id: 701,
      status: 'fail',
      reason: 'Branch protection rules missing on default branch.',
      run_id: 'run-risk-1',
      created_at: '2026-12-14T16:01:00Z',
      ledger_seq: 2,
      risk_score: {
        id: 61,
        check_id: 402,
        level: 'critical',
        likelihood: 0.6,
        impact: 1.0,
        score: 60.0,
        owner: 'secops-lead',
        due_date: '2026-12-17',
        rationale:
          'Control A.5.15 status: fail. Criticality 5/5. Score 60.0 -> critical.',
      },
      approval: null,
    },
    {
      id: 403,
      control_id: 22,
      control_code: 'DPDP-S8',
      control_title: 'Security Safeguards Against Personal Data Breaches',
      framework_code: 'DPDP2023',
      evidence_id: 702,
      status: 'fail',
      reason: 'Security policy document missing.',
      run_id: 'run-risk-1',
      created_at: '2026-12-14T16:02:00Z',
      ledger_seq: 3,
      risk_score: {
        id: 62,
        check_id: 403,
        level: 'high',
        likelihood: 0.6,
        impact: 0.8,
        score: 48.0,
        owner: 'compliance-lead',
        due_date: '2026-12-21',
        rationale:
          'Control DPDP-S8 status: fail. Criticality 4/5. Score 48.0 -> high.',
      },
      approval: null,
    },
    {
      id: 404,
      control_id: 23,
      control_code: 'A.8.9',
      control_title: 'Configuration Management Baseline',
      framework_code: 'ISO27001',
      evidence_id: null,
      status: 'error',
      reason: 'GitHub API query timed out while inspecting workflows.',
      run_id: 'run-risk-1',
      created_at: '2026-12-14T16:03:00Z',
      ledger_seq: 4,
      risk_score: {
        id: 63,
        check_id: 404,
        level: 'medium',
        likelihood: 0.3,
        impact: 0.8,
        score: 24.0,
        owner: 'platform-owner',
        due_date: '2026-12-28',
        rationale: 'Control A.8.9 status: error. Score 24.0 -> medium.',
      },
      approval: {
        id: 91,
        check_id: 404,
        approver: 'prior.reviewer@example.com',
        decision: 'approved',
        comment: 'Transient timeout verified on manual inspection.',
        created_at: '2026-12-14T16:10:00Z',
        ledger_seq: 5,
      },
    },
    {
      id: 399,
      control_id: 21,
      control_code: 'A.5.15',
      control_title: 'Access Control & Branch Protection Policy Enforcement',
      framework_code: 'ISO27001',
      evidence_id: null,
      status: 'fail',
      reason: 'Older run branch protection check failed.',
      run_id: 'run-risk-0',
      created_at: '2026-12-13T16:00:00Z',
      ledger_seq: 1,
      risk_score: {
        id: 55,
        check_id: 399,
        level: 'low',
        likelihood: 0.1,
        impact: 0.6,
        score: 6.0,
        owner: 'secops-lead',
        due_date: '2027-01-12',
        rationale: 'Historical check score.',
      },
      approval: {
        id: 80,
        check_id: 399,
        approver: 'ciso@example.com',
        decision: 'rejected',
        comment: 'Cannot waive branch protection requirement.',
        created_at: '2026-12-13T17:00:00Z',
        ledger_seq: 2,
      },
    },
  ]
}

describe('UI-04D Risk Management & Approvals Modules', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('loads Risk Management statistics, filters, detail drawer evidence, empty and error states', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.risk.tok')

    const checksData = buildInitialChecks()
    let riskChecksMode: 'populated' | 'empty' | 'error' = 'populated'

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-risk',
            email: 'risk.officer@example.com',
            name: 'Risk Officer',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.includes('/evidence/701')) {
        return { ok: true, status: 200, json: async () => EVIDENCE_LIST_FIXTURE[0] }
      }
      if (url.includes('/checks?run_id=')) {
        return {
          ok: true,
          status: 200,
          json: async () => checksData.filter((c) => c.run_id === 'run-risk-1'),
        }
      }
      if (url.endsWith('/checks')) {
        if (riskChecksMode === 'error') {
          return {
            ok: false,
            status: 500,
            json: async () => ({ detail: 'Risk service temporarily unavailable.' }),
          }
        }
        if (riskChecksMode === 'empty') {
          return { ok: true, status: 200, json: async () => [] }
        }
        return { ok: true, status: 200, json: async () => checksData }
      }
      return { ok: true, status: 200, json: async () => DASHBOARD_FIXTURE }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('risk.officer@example.com')
    ).toBeInTheDocument()

    // Navigate to Risk Management
    await user.click(screen.getByRole('button', { name: /^Risk Management$/i }))
    expect(
      await screen.findByRole('heading', { name: 'Risk Management', level: 2 })
    ).toBeInTheDocument()

    // Risk statistics derived from backend records (4 checks carry risk_score)
    expect(await screen.findByTestId('risk-stat-total')).toHaveTextContent('4')
    expect(screen.getByTestId('risk-stat-critical')).toHaveTextContent('1')
    expect(screen.getByTestId('risk-stat-high')).toHaveTextContent('1')
    expect(screen.getByTestId('risk-stat-medium')).toHaveTextContent('1')
    expect(screen.getByTestId('risk-stat-low')).toHaveTextContent('1')

    // Inventory fields visible
    expect(screen.getByText('Risk #61')).toBeInTheDocument()
    expect(screen.getByText('DPDP-S8')).toBeInTheDocument()
    expect(
      within(screen.getByRole('table')).getByText('platform-owner')
    ).toBeInTheDocument()

    // Filter by Severity = critical
    await user.selectOptions(
      screen.getByLabelText('Filter by risk level'),
      'critical'
    )
    expect(screen.getByText('Risk #61')).toBeInTheDocument()
    expect(screen.queryByText('DPDP-S8')).not.toBeInTheDocument()

    // Reset via All Severities, then search & filter by owner
    await user.selectOptions(
      screen.getByLabelText('Filter by risk level'),
      'all'
    )
    await user.selectOptions(
      screen.getByLabelText('Filter by risk owner'),
      'compliance-lead'
    )
    expect(screen.getByText('DPDP-S8')).toBeInTheDocument()
    expect(screen.queryByText('Risk #61')).not.toBeInTheDocument()

    // Empty search result + Reset Filters button
    await user.type(
      screen.getByLabelText('Search risk inventory'),
      'nonexistent-query'
    )
    expect(
      await screen.findByText('No matching risk records')
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reset Filters' }))

    // Open Risk Detail Drawer for Risk #61 (Check #402)
    await user.click(screen.getByText('Risk #61'))
    const dialog = await screen.findByRole('dialog', {
      name: /A\.5\.15 · Risk #61/i,
    })
    expect(
      within(dialog).getByText(
        /Control A\.5\.15 status: fail\. Criticality 5\/5\./i
      )
    ).toBeInTheDocument()
    expect(within(dialog).getByText('secops-lead')).toBeInTheDocument()
    expect(within(dialog).getByText('2026-12-17')).toBeInTheDocument()
    expect(
      await within(dialog).findByText(
        /Main branch does not enforce required pull request reviews\./i
      )
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        'aaaa1111bbbb2222cccc3333dddd4444eeee5555ffff66667777888899990000'
      )
    ).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Close panel' }))

    // Error state + retry
    riskChecksMode = 'error'
    await user.click(screen.getByRole('button', { name: /Reload Risks/i }))
    expect(
      await screen.findByText('Unable to load risk register')
    ).toBeInTheDocument()

    // Empty state on reload
    riskChecksMode = 'empty'
    await user.click(screen.getByRole('button', { name: 'Retry Loading' }))
    expect(
      await screen.findByText('No risk records available')
    ).toBeInTheDocument()
  })

  it('handles Approvals queue filtering, Google identity prefill, approve/reject payloads, duplicate guard, error recovery, and refresh', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.app.tok')

    const checksState = buildInitialChecks()
    const approveCalls: Array<{ url: string; body: Record<string, string> }> = []
    let gatePromise: Promise<void> | null = null
    let failNextApproval = false
    let dashboardLoads = 0

    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              subject: 'sub-approver',
              email: 'google.auditor@example.com',
              name: 'Google Auditor',
              picture: '',
              auth_type: 'google',
            }),
          }
        }
        if (url.endsWith('/dashboard')) {
          dashboardLoads += 1
          return { ok: true, status: 200, json: async () => DASHBOARD_FIXTURE }
        }
        if (url.endsWith('/evidence')) {
          return { ok: true, status: 200, json: async () => EVIDENCE_LIST_FIXTURE }
        }
        if (url.includes('/evidence/701')) {
          return { ok: true, status: 200, json: async () => EVIDENCE_LIST_FIXTURE[0] }
        }
        if (url.includes('/evidence/702')) {
          return { ok: true, status: 200, json: async () => EVIDENCE_LIST_FIXTURE[1] }
        }
        if (url.includes('/controls/21/mappings')) {
          return { ok: true, status: 200, json: async () => MAPPINGS_FIXTURE }
        }
        if (url.includes('/controls/22/mappings')) {
          return { ok: true, status: 200, json: async () => [] }
        }
        if (url.includes('/checks/') && url.endsWith('/approve')) {
          const parsedBody = JSON.parse(String(init?.body ?? '{}')) as Record<
            string,
            string
          >
          approveCalls.push({ url, body: parsedBody })

          if (gatePromise) {
            const pending = gatePromise
            gatePromise = null
            await pending
          }

          if (failNextApproval) {
            failNextApproval = false
            return {
              ok: false,
              status: 400,
              json: async () => ({
                detail: 'Simulated backend approval error',
              }),
            }
          }

          const checkId = Number(url.match(/\/checks\/(\d+)\/approve/)?.[1] ?? 0)
          const recorded = {
            id: 500 + approveCalls.length,
            check_id: checkId,
            approver: parsedBody.approver,
            decision: parsedBody.decision as 'approved' | 'rejected',
            comment: parsedBody.comment,
            created_at: '2026-12-14T16:30:00Z',
            ledger_seq: 11 + approveCalls.length,
          }
          const target = checksState.find((c) => c.id === checkId)
          if (target) {
            target.approval = recorded
          }
          return { ok: true, status: 200, json: async () => recorded }
        }
        if (url.includes('/checks?run_id=')) {
          return {
            ok: true,
            status: 200,
            json: async () => checksState.filter((c) => c.run_id === 'run-risk-1'),
          }
        }
        if (url.endsWith('/checks')) {
          return { ok: true, status: 200, json: async () => [...checksState] }
        }
        return { ok: true, status: 200, json: async () => DASHBOARD_FIXTURE }
      }
    )
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('google.auditor@example.com')
    ).toBeInTheDocument()

    // Navigate to Approvals
    await user.click(screen.getByRole('button', { name: /^Approvals$/i }))
    expect(
      await screen.findByRole('heading', { name: 'Approvals', level: 2 })
    ).toBeInTheDocument()

    // Pending queue defaults to 2 pending checks (#402 and #403)
    expect(await screen.findByTestId('approvals-pending-count')).toHaveTextContent(
      '2'
    )
    expect(screen.getByText('#402')).toBeInTheDocument()
    expect(screen.getByText('#403')).toBeInTheDocument()
    expect(screen.getByText('branch_protection')).toBeInTheDocument()
    expect(screen.queryByText('#404')).not.toBeInTheDocument()

    // Switch to Rejected tab to verify filtering (#399 is rejected)
    await user.click(screen.getByRole('tab', { name: /Rejected/i }))
    expect(screen.getByText('#399')).toBeInTheDocument()
    expect(screen.queryByText('#402')).not.toBeInTheDocument()

    // Back to Pending Review tab and open Check #402
    await user.click(screen.getByRole('tab', { name: /Pending Review/i }))
    await user.click(screen.getByText('#402'))

    const drawer = await screen.findByRole('dialog', {
      name: /Check #402 · A\.5\.15/i,
    })

    // Check details, risk, evidence hash, cross-framework mappings, and prior history (#399)
    expect(
      within(drawer).getByText('Branch protection rules missing on default branch.')
    ).toBeInTheDocument()
    expect(
      await within(drawer).findByText(
        'aaaa1111bbbb2222cccc3333dddd4444eeee5555ffff66667777888899990000'
      )
    ).toBeInTheDocument()
    expect(
      await within(drawer).findByText(/DPDP-S8/i)
    ).toBeInTheDocument()
    expect(
      within(drawer).getByText('Cannot waive branch protection requirement.')
    ).toBeInTheDocument()

    // Google identity prefill verified
    const approverInput = within(drawer).getByLabelText(
      'Approval Drawer Approver'
    ) as HTMLInputElement
    expect(approverInput.value).toBe('google.auditor@example.com')

    // Error handling on failed POST /approve
    failNextApproval = true
    await user.type(
      within(drawer).getByLabelText('Approval Drawer Comment'),
      'Compensating controls applied.'
    )
    await user.click(within(drawer).getByRole('button', { name: 'Approve Check' }))
    expect(
      await within(drawer).findByText('Simulated backend approval error')
    ).toBeInTheDocument()

    // Duplicate-submission prevention while request is in flight
    let resolveGate!: () => void
    gatePromise = new Promise<void>((res) => {
      resolveGate = res
    })

    const dashboardLoadsBefore = dashboardLoads
    const callsBeforeApprove = approveCalls.length

    const approveBtn = within(drawer).getByRole('button', {
      name: 'Approve Check',
    })
    await user.click(approveBtn)
    await user.click(approveBtn)

    await waitFor(() => {
      expect(approveCalls.length).toBe(callsBeforeApprove + 1)
    })
    resolveGate()

    // Success feedback & exact payload + refresh of dashboard and pending count (2 -> 1)
    expect(
      await within(drawer).findByText(
        /Decision \(approved\) recorded by google\.auditor@example\.com · Ledger #13\./i
      )
    ).toBeInTheDocument()

    const latestApproveCall = approveCalls[approveCalls.length - 1]
    expect(latestApproveCall.url).toContain('/checks/402/approve')
    expect(latestApproveCall.body).toEqual({
      approver: 'google.auditor@example.com',
      decision: 'approved',
      comment: 'Compensating controls applied.',
    })

    await waitFor(() => {
      expect(screen.getByTestId('approvals-pending-count')).toHaveTextContent('1')
      expect(dashboardLoads).toBeGreaterThan(dashboardLoadsBefore)
    })

    await user.click(within(drawer).getByRole('button', { name: 'Close panel' }))

    // Reject flow on Check #403
    await user.click(screen.getByText('#403'))
    const rejectDrawer = await screen.findByRole('dialog', {
      name: /Check #403 · DPDP-S8/i,
    })
    await user.type(
      within(rejectDrawer).getByLabelText('Approval Drawer Comment'),
      'Missing SECURITY.md must be remediated before sign-off.'
    )
    await user.click(
      within(rejectDrawer).getByRole('button', { name: 'Reject Check' })
    )

    expect(
      await within(rejectDrawer).findByText(
        /Decision \(rejected\) recorded by google\.auditor@example\.com/i
      )
    ).toBeInTheDocument()

    const latestRejectCall = approveCalls[approveCalls.length - 1]
    expect(latestRejectCall.url).toContain('/checks/403/approve')
    expect(latestRejectCall.body).toEqual({
      approver: 'google.auditor@example.com',
      decision: 'rejected',
      comment: 'Missing SECURITY.md must be remediated before sign-off.',
    })

    await waitFor(() => {
      expect(screen.getByTestId('approvals-pending-count')).toHaveTextContent('0')
    })
  })
})
