import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { DEMO_KEY_STORAGE_KEY } from '../../api'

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

describe('Demo Access Flow', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.localStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders the demo access screen when no key is stored', () => {
    render(<App />)
    expect(screen.getByText('Protected Hackathon Demo Access')).toBeInTheDocument()
    expect(screen.getByLabelText('Demo Access Key')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Unlock Demo' })).toBeInTheDocument()
  })

  it('shows invalid-key feedback on HTTP 401 and does not store key', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ detail: 'Valid demo access key required.' }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    await user.type(screen.getByLabelText('Demo Access Key'), 'wrong-demo-key')
    await user.click(screen.getByRole('button', { name: 'Unlock Demo' }))

    expect(
      await screen.findByText(
        'Invalid demo access key. Please verify the key and try again.'
      )
    ).toBeInTheDocument()
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()
    expect(window.localStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()
  })

  it('verifies key, attaches Authorization header, unlocks dashboard, and logs out', async () => {
    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = String(input)
      if (url.endsWith('/frameworks')) {
        return {
          ok: true,
          status: 200,
          json: async () => [{ code: 'ISO27001' }],
        }
      }
      return {
        ok: true,
        status: 200,
        json: async () => COLD_START_DASHBOARD,
      }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    await user.type(screen.getByLabelText('Demo Access Key'), 'valid-test-key')
    await user.click(screen.getByRole('button', { name: 'Unlock Demo' }))

    expect(await screen.findByText('Get started')).toBeInTheDocument()
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBe(
      'valid-test-key'
    )
    expect(window.localStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()

    expect(fetchMock).toHaveBeenCalledTimes(2)
    const firstHeaders = fetchMock.mock.calls[0][1]?.headers as Record<
      string,
      string
    >
    const secondHeaders = fetchMock.mock.calls[1][1]?.headers as Record<
      string,
      string
    >
    expect(firstHeaders.Authorization).toBe('Bearer valid-test-key')
    expect(secondHeaders.Authorization).toBe('Bearer valid-test-key')

    await user.click(screen.getByRole('button', { name: 'Log out' }))
    expect(screen.getByText('Protected Hackathon Demo Access')).toBeInTheDocument()
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()
  })

  it('clears expired or rejected session keys when dashboard returns HTTP 401', async () => {
    window.sessionStorage.setItem(DEMO_KEY_STORAGE_KEY, 'stale-key')
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ detail: 'Valid demo access key required.' }),
    })
    vi.stubGlobal('fetch', fetchMock)

    render(<App />)

    await waitFor(() => {
      expect(
        screen.getByText(
          'Your demo session key is invalid or expired. Please sign in again.'
        )
      ).toBeInTheDocument()
    })
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()
  })
})
