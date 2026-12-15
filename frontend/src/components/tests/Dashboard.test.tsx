import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'
import LedgerCard from '../LedgerCard'
import RiskBars from '../RiskBars'

const ACTIVE_DASHBOARD = {
  status: 'active',
  message: null,
  trust_score: {
    score: 78.4,
    grade: 'B',
    components: {
      compliance: { weight: 0.4, value: 0.833, contribution: 33.3 },
      ledger: { weight: 0.3, value: 1.0, contribution: 30.0 },
      approvals: { weight: 0.2, value: 0.25, contribution: 5.0 },
      freshness: { weight: 0.1, value: 1.0, contribution: 10.1 },
    },
  },
  most_recent_run: {
    run_id: 'run-1',
    framework_code: 'ISO27001',
    collected_at: '2026-12-14T15:00:00Z',
    total: 6,
    passed: 5,
    failed: 1,
    errors: 0,
    compliance_pct: 83.3,
    pending_approvals: 1,
  },
  summary: {
    total_runs: 2,
    total_checks: 11,
    avg_compliance: 81.8,
    critical_risks: 0,
    high_risks: 1,
    medium_risks: 1,
    low_risks: 0,
    pending_approvals: 1,
  },
  risk_breakdown: { critical: 0, high: 1, medium: 1, low: 0 },
  ledger: {
    entry_count: 14,
    verification_ok: true,
    merkle_root: 'abcdef1234567890abcdef1234567890abcdef1234567890',
    errors: [],
  },
  runs: [
    {
      run_id: 'run-1',
      framework_code: 'ISO27001',
      collected_at: '2026-12-14T15:00:00Z',
      total: 6,
      passed: 5,
      failed: 1,
      errors: 0,
      compliance_pct: 83.3,
      pending_approvals: 1,
    },
    {
      run_id: 'run-2',
      framework_code: 'DPDP2023',
      collected_at: '2026-12-14T14:00:00Z',
      total: 5,
      passed: 4,
      failed: 1,
      errors: 0,
      compliance_pct: 80.0,
      pending_approvals: 0,
    },
  ],
}

describe('UI-03 Dashboard Redesign', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders KPI summary strip, redesigned sections, run selection, collect & evaluate, and refresh feedback', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.session.tok')

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-dash',
            email: 'auditor@example.com',
            name: 'Lead Auditor',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.includes('/checks?run_id=run-2')) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              id: 22,
              control_id: 7,
              control_code: 'DPDP-6',
              control_title: 'Consent notice & purpose limitation',
              framework_code: 'DPDP2023',
              evidence_id: 8,
              status: 'pass',
              reason: 'Consent artifact verified.',
              run_id: 'run-2',
              created_at: '2026-12-14T14:00:00Z',
              ledger_seq: 9,
              risk_score: null,
              approval: null,
            },
          ],
        }
      }
      if (url.includes('/checks?run_id=')) {
        return {
          ok: true,
          status: 200,
          json: async () => [],
        }
      }
      if (url.endsWith('/evidence/collect')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            run_id: 'run-3',
            repo: 'acme/grc-repo',
            framework_code: 'DPDP2023',
            evidence_count: 5,
            present: 5,
            missing: 0,
            error: 0,
          }),
        }
      }
      if (url.endsWith('/checks/evaluate')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            run_id: 'run-3',
            total_checks: 5,
            passed: 5,
            failed: 0,
            errors: 0,
            risk_scores_created: 0,
            ledger_entries: 5,
          }),
        }
      }
      return { ok: true, status: 200, json: async () => ACTIVE_DASHBOARD }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    // Section 01 + 02 KPI strip + 03-07 panels
    expect(await screen.findByText('Compliance Overview')).toBeInTheDocument()
    const kpiSection = screen.getByLabelText('Key posture metrics')
    expect(kpiSection).toHaveTextContent('78.4')
    expect(kpiSection).toHaveTextContent('81.8%')
    expect(kpiSection).toHaveTextContent('14')

    expect(screen.getByRole('heading', { name: 'Risk Analytics' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Run History' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Run Audit' })).toBeInTheDocument()

    // Section 06: Selecting run-2 updates checks and displays feedback toast
    await user.click(screen.getByText('DPDP2023'))
    expect(await screen.findByText('DPDP-6')).toBeInTheDocument()
    expect(screen.getByText('Run selected')).toBeInTheDocument()

    // Section 01: Sync Posture triggers refresh and toast feedback
    await user.click(screen.getByRole('button', { name: 'Sync Posture' }))
    expect(await screen.findByText('Posture synchronized')).toBeInTheDocument()

    // Section 07: Collect & Evaluate workflow runs collect + evaluate + reload
    await user.click(
      screen.getByRole('button', { name: /DPDP2023 \(5 controls\)/i })
    )
    const repoInput = screen.getByLabelText('GitHub Repository')
    await user.clear(repoInput)
    await user.type(repoInput, 'acme/grc-repo')
    await user.click(
      screen.getByRole('button', { name: 'Collect & Evaluate' })
    )

    expect(await screen.findByText('Audit run complete')).toBeInTheDocument()
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).endsWith('/evidence/collect'))
      ).toBe(true)
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).endsWith('/checks/evaluate'))
      ).toBe(true)
    })
  })

  it('handles zero-risk and empty-ledger states cleanly and supports copying Merkle root', async () => {
    const user = userEvent.setup()
    const writeTextMock = vi
      .spyOn(navigator.clipboard, 'writeText')
      .mockResolvedValue(undefined)
    render(
      <div>
        <RiskBars breakdown={{ critical: 0, high: 0, medium: 0, low: 0 }} />
        <LedgerCard
          ledger={{
            entry_count: 0,
            verification_ok: true,
            merkle_root: '',
            errors: [],
          }}
        />
        <LedgerCard
          ledger={{
            entry_count: 5,
            verification_ok: true,
            merkle_root: '1234567890abcdef1234567890abcdef',
            errors: [],
          }}
        />
      </div>
    )

    expect(screen.getByText('Zero open risk findings')).toBeInTheDocument()
    expect(screen.getByText('No ledger entries sealed yet')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Copy Merkle root' }))
    expect(writeTextMock).toHaveBeenCalledWith(
      '1234567890abcdef1234567890abcdef'
    )
    expect(screen.getByText('Copied')).toBeInTheDocument()
  })
})
