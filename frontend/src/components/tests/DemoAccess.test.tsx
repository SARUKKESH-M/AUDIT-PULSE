import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'

const COLD_START_DASHBOARD = {
  status: 'cold_start',
  message: null,
  trust_score: {
    score: 0,
    grade: 'F',
    components: {
      compliance: { weight: 0.4, value: 0, contribution: 0 },
      ledger: { weight: 0.3, value: 1, contribution: 30 },
      approvals: { weight: 0.2, value: 0, contribution: 0 },
      freshness: { weight: 0.1, value: 0, contribution: 0 },
    },
  },
  most_recent_run: null,
  summary: {
    total_runs: 0,
    total_checks: 0,
    avg_compliance: 0,
    critical_risks: 0,
    high_risks: 0,
    medium_risks: 0,
    low_risks: 0,
    pending_approvals: 0,
  },
  risk_breakdown: { critical: 0, high: 0, medium: 0, low: 0 },
  ledger: {
    entry_count: 0,
    verification_ok: true,
    merkle_root: 'e3b0c442',
    errors: [],
  },
  runs: [],
}

describe('Google-Only Access Screen & Session Lifecycle', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders only Google sign-in UI with no legacy demo-key input', () => {
    render(<App />)
    expect(screen.getByText('AuditPulse')).toBeInTheDocument()
    expect(screen.getByText('Continuous GRC Platform')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Continue with Google' })
    ).toBeInTheDocument()
    expect(screen.queryByLabelText('Demo Access Key')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Unlock Demo' })
    ).not.toBeInTheDocument()
  })

  it('restores valid session via /auth/me, attaches Bearer header, and clears session on logout', async () => {
    const validToken = 'signed_payload.signed_sig'
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, validToken)

    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              subject: 'google-sub-1',
              email: 'auditor@example.com',
              name: 'Auditor',
              picture: '',
              auth_type: 'google',
            }),
          }
        }
        if (url.endsWith('/auth/logout')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({ logged_out: true }),
          }
        }
        return {
          ok: true,
          status: 200,
          json: async () => COLD_START_DASHBOARD,
        }
      }
    )
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(await screen.findByText('Get started')).toBeInTheDocument()
    expect(screen.getByText('auditor@example.com')).toBeInTheDocument()
    expect(window.localStorage.length).toBe(0)

    const meHeaders = fetchMock.mock.calls[0][1]?.headers as Record<
      string,
      string
    >
    const dashHeaders = fetchMock.mock.calls[1][1]?.headers as Record<
      string,
      string
    >
    expect(meHeaders.Authorization).toBe(`Bearer ${validToken}`)
    expect(dashHeaders.Authorization).toBe(`Bearer ${validToken}`)

    await user.click(screen.getByRole('button', { name: 'Log out' }))
    expect(
      screen.getByRole('button', { name: 'Continue with Google' })
    ).toBeInTheDocument()
    expect(window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY)).toBeNull()
  })

  it('clears expired or revoked session tokens when /auth/me or dashboard returns HTTP 401', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'revoked-token')
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({
        detail: 'Valid authentication credentials required.',
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<App />)

    await waitFor(() => {
      expect(
        screen.getByText(
          'Your session is invalid or expired. Please sign in again.'
        )
      ).toBeInTheDocument()
    })
    expect(window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY)).toBeNull()
  })
})
