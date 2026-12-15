import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'
import type { CheckItem } from '../../types'

const DASHBOARD_MULTI_RUN = {
  status: 'active',
  message: null,
  trust_score: {
    score: 82.0,
    grade: 'B',
    components: {
      compliance: { weight: 0.4, value: 0.8, contribution: 32.0 },
      ledger: { weight: 0.3, value: 1.0, contribution: 30.0 },
      approvals: { weight: 0.2, value: 0.5, contribution: 10.0 },
      freshness: { weight: 0.1, value: 1.0, contribution: 10.0 },
    },
  },
  most_recent_run: {
    run_id: 'run-new',
    framework_code: 'ISO27001',
    collected_at: '2026-12-14T15:00:00Z',
    total: 2,
    passed: 1,
    failed: 1,
    errors: 0,
    compliance_pct: 50.0,
    pending_approvals: 1,
  },
  summary: {
    total_runs: 2,
    total_checks: 4,
    avg_compliance: 65.0,
    critical_risks: 0,
    high_risks: 1,
    medium_risks: 0,
    low_risks: 0,
    pending_approvals: 1,
  },
  risk_breakdown: { critical: 0, high: 1, medium: 0, low: 0 },
  ledger: {
    entry_count: 8,
    verification_ok: true,
    merkle_root: 'fedcba0987654321fedcba0987654321',
    errors: [],
  },
  runs: [
    {
      run_id: 'run-new',
      framework_code: 'ISO27001',
      collected_at: '2026-12-14T15:00:00Z',
      total: 2,
      passed: 1,
      failed: 1,
      errors: 0,
      compliance_pct: 50.0,
      pending_approvals: 1,
    },
    {
      run_id: 'run-old',
      framework_code: 'ISO27001',
      collected_at: '2026-12-13T15:00:00Z',
      total: 2,
      passed: 0,
      failed: 2,
      errors: 0,
      compliance_pct: 0.0,
      pending_approvals: 2,
    },
  ],
}

const CHECKS_FOR_RUN_NEW: CheckItem[] = [
  {
    id: 101,
    control_id: 1,
    control_code: 'A.5.1',
    control_title:
      'Comprehensive Policies for Information Security Across Organizational Entities',
    framework_code: 'ISO27001',
    evidence_id: 501,
    status: 'pass',
    reason: 'SECURITY.md verified.',
    run_id: 'run-new',
    created_at: '2026-12-14T15:00:00Z',
    ledger_seq: 1,
    risk_score: null,
    approval: null,
  },
  {
    id: 102,
    control_id: 2,
    control_code: 'A.5.7',
    control_title:
      'Threat Intelligence Collection and Continuous Vulnerability Advisories',
    framework_code: 'ISO27001',
    evidence_id: 502,
    status: 'fail',
    reason: 'Threat advisory feed configuration file is missing.',
    run_id: 'run-new',
    created_at: '2026-12-14T15:00:00Z',
    ledger_seq: 2,
    risk_score: {
      id: 12,
      check_id: 102,
      level: 'high',
      likelihood: 0.8,
      impact: 0.75,
      score: 60.0,
      owner: 'secops-lead',
      due_date: '2026-12-28',
      rationale: 'Missing threat intelligence evidence elevates exposure.',
    },
    approval: null,
  },
]

describe('UI-04A Audits & Checks Module', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('supports search, status filters, full check detail drawer with evidence/mappings, approval sign-off, and drift comparison', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.jwt.tok')

    const checksState: CheckItem[] = CHECKS_FOR_RUN_NEW.map((c) => ({ ...c }))
    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              subject: 'sub-audit',
              email: 'lead.auditor@example.com',
              name: 'Lead Auditor',
              picture: '',
              auth_type: 'google',
            }),
          }
        }
        if (url.includes('/checks?run_id=run-new')) {
          return { ok: true, status: 200, json: async () => checksState }
        }
        if (url.endsWith('/evidence/502')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              id: 502,
              source: 'github_mock:acme/repo',
              control_id: 2,
              control_code: 'A.5.7',
              control_title: checksState[1].control_title,
              framework_code: 'ISO27001',
              spec_kind: 'file_exists',
              status: 'missing',
              content_hash: 'sha256deadbeef1234567890abcdef',
              collected_at: '2026-12-14T15:00:00Z',
              raw: { checked_path: '.github/threat-intel.yml', exists: false },
              detail: 'File .github/threat-intel.yml not found in repo.',
              run_id: 'run-new',
            }),
          }
        }
        if (url.endsWith('/controls/2/mappings')) {
          return {
            ok: true,
            status: 200,
            json: async () => [
              {
                mapping_id: 9,
                this_control_id: 2,
                this_control_code: 'A.5.7',
                this_framework_code: 'ISO27001',
                other_control_id: 8,
                other_control_code: 'DPDP-8(5)',
                other_framework_code: 'DPDP2023',
                other_control_title: 'Reasonable security safeguards',
                similarity: 0.88,
                note: 'Both mandate continuous threat monitoring.',
              },
            ],
          }
        }
        if (url.endsWith('/checks/102/approve')) {
          const reqBody = JSON.parse(String(init?.body))
          const approvalRecord = {
            id: 77,
            check_id: 102,
            approver: reqBody.approver,
            decision: reqBody.decision,
            comment: reqBody.comment,
            created_at: '2026-12-14T15:05:00Z',
            ledger_seq: 3,
          }
          checksState[1] = {
            ...checksState[1],
            approval: approvalRecord,
          }
          return { ok: true, status: 200, json: async () => approvalRecord }
        }
        if (url.includes('/drift?')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              run_a: 'run-old',
              run_b: 'run-new',
              drift_detected: true,
              summary: {
                total_compared: 2,
                improvements: 1,
                regressions: 0,
                unchanged: 1,
              },
              changes: [
                {
                  control_code: 'A.5.1',
                  control_title: checksState[0].control_title,
                  change_type: 'status_changed',
                  status_a: 'fail',
                  status_b: 'pass',
                  direction: 'improvement',
                },
                {
                  control_code: 'A.5.7',
                  control_title: checksState[1].control_title,
                  change_type: 'unchanged',
                  status_a: 'fail',
                  status_b: 'fail',
                  direction: 'none',
                },
              ],
            }),
          }
        }
        return { ok: true, status: 200, json: async () => DASHBOARD_MULTI_RUN }
      }
    )
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('lead.auditor@example.com')
    ).toBeInTheDocument()

    // Navigate to Audits & Checks module
    await user.click(screen.getByRole('button', { name: /Audits & Checks/i }))
    expect(
      await screen.findByRole('heading', {
        name: /Audits & Compliance Checks/i,
      })
    ).toBeInTheDocument()

    // Full control title is shown without 40-char truncation
    expect(
      screen.getByText(
        'Comprehensive Policies for Information Security Across Organizational Entities'
      )
    ).toBeInTheDocument()

    // Search filters down to A.5.7
    const searchInput = screen.getByLabelText('Search compliance checks')
    await user.type(searchInput, 'Threat')
    expect(
      screen.queryByText(
        'Comprehensive Policies for Information Security Across Organizational Entities'
      )
    ).not.toBeInTheDocument()
    expect(screen.getByText('secops-lead')).toBeInTheDocument()
    await user.clear(searchInput)

    // Status tab filters to Pending Approval
    await user.click(screen.getByRole('tab', { name: /Pending Approval/i }))
    expect(screen.getByText('A.5.7')).toBeInTheDocument()
    expect(screen.queryByText('A.5.1')).not.toBeInTheDocument()

    // Open Check Detail Drawer
    await user.click(screen.getByRole('button', { name: 'Review' }))
    expect(
      await screen.findByText('Missing threat intelligence evidence elevates exposure.')
    ).toBeInTheDocument()
    expect(
      await screen.findByText('sha256deadbeef1234567890abcdef')
    ).toBeInTheDocument()
    expect(await screen.findByText('DPDP-8(5)')).toBeInTheDocument()
    expect(screen.getByText('88% match')).toBeInTheDocument()
    expect(screen.getByText('80%')).toBeInTheDocument()
    expect(screen.getByText('75%')).toBeInTheDocument()

    // Approver field pre-filled with Google email
    const approverInput = screen.getByLabelText(
      'Drawer Approver'
    ) as HTMLInputElement
    expect(approverInput.value).toBe('lead.auditor@example.com')

    await user.type(
      screen.getByLabelText('Drawer Comment'),
      'Compensating WAF monitoring verified.'
    )
    await user.click(screen.getByRole('button', { name: 'Approve Check' }))

    expect(
      await screen.findByText(
        'Decision (approved) recorded by lead.auditor@example.com.'
      )
    ).toBeInTheDocument()

    const approveCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith('/checks/102/approve')
    )
    expect(approveCall).toBeDefined()
    expect(JSON.parse(String(approveCall?.[1]?.body))).toEqual({
      approver: 'lead.auditor@example.com',
      decision: 'approved',
      comment: 'Compensating WAF monitoring verified.',
    })

    // Close drawer and verify Drift Comparison panel
    await user.click(screen.getByRole('button', { name: 'Close panel' }))
    await user.click(screen.getByRole('button', { name: 'Compare' }))

    expect(await screen.findByText('DRIFT DETECTED')).toBeInTheDocument()
    expect(screen.getByText('FAIL → PASS')).toBeInTheDocument()
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) =>
          String(u).includes('/drift?run_a=run-old&run_b=run-new')
        )
      ).toBe(true)
    })
  })
})
