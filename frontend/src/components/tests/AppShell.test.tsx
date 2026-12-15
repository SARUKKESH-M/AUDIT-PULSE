import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'
import { AlertBanner, Button, SlideOverDrawer } from '../ui'

const ACTIVE_DASHBOARD = {
  status: 'active',
  message: null,
  trust_score: {
    score: 84.5,
    grade: 'B',
    components: {
      compliance: { weight: 0.4, value: 0.85, contribution: 34 },
      ledger: { weight: 0.3, value: 1, contribution: 30 },
      approvals: { weight: 0.2, value: 0.5, contribution: 10 },
      freshness: { weight: 0.1, value: 1, contribution: 10.5 },
    },
  },
  most_recent_run: {
    run_id: 'run-ui02',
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
    total_runs: 1,
    total_checks: 6,
    avg_compliance: 83.3,
    critical_risks: 0,
    high_risks: 1,
    medium_risks: 0,
    low_risks: 0,
    pending_approvals: 1,
  },
  risk_breakdown: { critical: 0, high: 1, medium: 0, low: 0 },
  ledger: {
    entry_count: 6,
    verification_ok: true,
    merkle_root: 'abcdef1234567890abcdef1234567890',
    errors: [],
  },
  runs: [
    {
      run_id: 'run-ui02',
      framework_code: 'ISO27001',
      collected_at: '2026-12-14T15:00:00Z',
      total: 6,
      passed: 5,
      failed: 1,
      errors: 0,
      compliance_pct: 83.3,
      pending_approvals: 1,
    },
  ],
}

describe('UI-02 Application Shell & Design System', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('navigates between Overview, scheduled module shells, Settings, and Quick Run drawer', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.session.tok')

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-shell',
            email: 'shell.user@example.com',
            name: 'Shell Tester',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.includes('/checks')) {
        return { ok: true, status: 200, json: async () => [] }
      }
      return { ok: true, status: 200, json: async () => ACTIVE_DASHBOARD }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(await screen.findByText('shell.user@example.com')).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Trust Score' })
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Risk Analytics' })
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { name: 'Evidence Ledger' })
    ).toBeInTheDocument()

    // Collapse & expand desktop sidebar
    await user.click(screen.getByRole('button', { name: 'Collapse sidebar' }))
    expect(
      screen.getByRole('button', { name: 'Expand sidebar' })
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Expand sidebar' }))

    // Navigate to Reports module
    await user.click(screen.getByRole('button', { name: /Reports/i }))
    expect(
      await screen.findByRole('heading', { name: 'Reports & Exports', level: 2 })
    ).toBeInTheDocument()

    // Navigate to Settings / Profile
    await user.click(
      screen.getByRole('button', { name: /Settings \/ Profile/i })
    )
    expect(screen.getByText('Account & Session Profile')).toBeInTheDocument()
    expect(screen.getByText('Shell Tester')).toBeInTheDocument()

    // Return to Overview
    await user.click(screen.getByRole('button', { name: /^Overview$/i }))
    await waitFor(() => {
      expect(screen.getByText('Run History')).toBeInTheDocument()
    })

    // Open and close Quick Run Audit drawer
    await user.click(screen.getByRole('button', { name: /Quick Run Audit/i }))
    expect(
      screen.getByRole('dialog', { name: 'Quick Run Audit' })
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Close panel' }))
    expect(
      screen.queryByRole('dialog', { name: 'Quick Run Audit' })
    ).not.toBeInTheDocument()
  })

  it('supports UI primitive loading, dismiss, and drawer Escape interactions', async () => {
    const onDismiss = vi.fn()
    const onClose = vi.fn()
    const user = userEvent.setup()

    render(
      <div>
        <Button loading>Saving</Button>
        <AlertBanner message="Policy mismatch" onDismiss={onDismiss} />
        <SlideOverDrawer open onClose={onClose} title="Detail Drawer">
          <p>Drawer content</p>
        </SlideOverDrawer>
      </div>
    )

    expect(screen.getByRole('button', { name: 'Saving' })).toBeDisabled()
    expect(screen.getByRole('alert')).toHaveTextContent('Policy mismatch')

    await user.click(screen.getByRole('button', { name: /Dismiss/i }))
    expect(onDismiss).toHaveBeenCalledTimes(1)

    await user.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
