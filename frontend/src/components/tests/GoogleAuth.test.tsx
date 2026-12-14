import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { DEMO_KEY_STORAGE_KEY, parseUtcTimestampMs } from '../../api'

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

describe('Google Authentication Flow (GA-04)', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.localStorage.clear()
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'test-google-client-id.apps.googleusercontent.com')
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
    delete window.google
  })

  it('retrieves nonce, initializes GIS with nonce, exchanges id_token, never persists id_token, and logs out', async () => {
    const serverNonce = 'server-nonce-abc123'
    const googleIdToken = 'raw.google.id_token.jwt.never.store'
    const appSessionToken = 'signed_payload_b64.signed_hmac_sig'

    let capturedInitConfig:
      | {
          client_id: string
          nonce?: string
          ux_mode?: string
          callback: (resp: { credential: string }) => void
        }
      | undefined

    const initializeMock = vi.fn((config) => {
      capturedInitConfig = config
    })
    const promptMock = vi.fn(() => {
      capturedInitConfig?.callback({ credential: googleIdToken })
    })
    window.google = {
      accounts: {
        id: {
          initialize: initializeMock,
          prompt: promptMock,
          renderButton: vi.fn(),
        },
      },
    }

    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = String(input)
        if (url.endsWith('/auth/google/nonce')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              nonce: serverNonce,
              expires_at: new Date(Date.now() + 300_000).toISOString(),
            }),
          }
        }
        if (url.endsWith('/auth/google')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              access_token: appSessionToken,
              token_type: 'bearer',
              expires_at: '2026-12-15T04:00:00Z',
              user: {
                subject: 'google-sub-1',
                email: 'auditor@example.com',
                name: 'Auditor User',
                picture: '',
                auth_type: 'google',
              },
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

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))

    expect(await screen.findByText('Get started')).toBeInTheDocument()
    expect(screen.getByText('auditor@example.com')).toBeInTheDocument()

    // Nonce passed to GIS initialize with popup mode
    expect(initializeMock).toHaveBeenCalledTimes(1)
    expect(capturedInitConfig?.client_id).toBe(
      'test-google-client-id.apps.googleusercontent.com'
    )
    expect(capturedInitConfig?.nonce).toBe(serverNonce)
    expect(capturedInitConfig?.ux_mode).toBe('popup')

    // id_token + nonce sent to POST /auth/google
    const authCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith('/auth/google')
    )
    expect(authCall).toBeDefined()
    expect(JSON.parse(String(authCall?.[1]?.body))).toEqual({
      id_token: googleIdToken,
      nonce: serverNonce,
    })

    // Only application access_token stored in sessionStorage; never id_token or localStorage
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBe(
      appSessionToken
    )
    expect(window.localStorage.length).toBe(0)
    for (let i = 0; i < window.sessionStorage.length; i += 1) {
      const key = window.sessionStorage.key(i)
      const val = key ? window.sessionStorage.getItem(key) : ''
      expect(val).not.toContain(googleIdToken)
    }

    // Authenticated dashboard call carries Bearer appSessionToken
    const dashCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith('/dashboard')
    )
    const dashHeaders = dashCall?.[1]?.headers as Record<string, string>
    expect(dashHeaders.Authorization).toBe(`Bearer ${appSessionToken}`)

    // Logout invokes POST /auth/logout and clears sessionStorage
    await user.click(screen.getByRole('button', { name: 'Log out' }))
    expect(
      screen.getByRole('button', { name: 'Continue with Google' })
    ).toBeInTheDocument()
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()

    const logoutCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith('/auth/logout')
    )
    expect(logoutCall).toBeDefined()
    const logoutHeaders = logoutCall?.[1]?.headers as Record<string, string>
    expect(logoutHeaders.Authorization).toBe(`Bearer ${appSessionToken}`)
  })

  it('restores authenticated user UI state via GET /auth/me on page refresh', async () => {
    const storedAppToken = 'restored_payload.restored_sig'
    window.sessionStorage.setItem(DEMO_KEY_STORAGE_KEY, storedAppToken)

    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              subject: 'google-sub-2',
              email: 'restored.user@gmail.com',
              name: 'Restored User',
              picture: '',
              auth_type: 'google',
            }),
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

    render(<App />)

    expect(
      await screen.findByText('restored.user@gmail.com')
    ).toBeInTheDocument()
    expect(await screen.findByText('Get started')).toBeInTheDocument()

    const meCall = fetchMock.mock.calls.find(([u]) =>
      String(u).endsWith('/auth/me')
    )
    const meHeaders = meCall?.[1]?.headers as Record<string, string>
    expect(meHeaders.Authorization).toBe(`Bearer ${storedAppToken}`)
  })

  it('clears token and returns to login when /auth/me returns HTTP 401', async () => {
    window.sessionStorage.setItem(DEMO_KEY_STORAGE_KEY, 'revoked.token')
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ detail: 'Session is invalid or revoked.' }),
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
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()
  })

  it('shows error and stores nothing when backend /auth/google rejects token with 401', async () => {
    let cb: ((resp: { credential: string }) => void) | undefined
    window.google = {
      accounts: {
        id: {
          initialize: (cfg) => {
            cb = cfg.callback
          },
          prompt: () => {
            cb?.({ credential: 'rejected.google.jwt' })
          },
        },
      },
    }

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/google/nonce')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            nonce: 'nonce-123',
            expires_at: new Date(Date.now() + 300_000).toISOString(),
          }),
        }
      }
      return {
        ok: false,
        status: 401,
        json: async () => ({ detail: 'Google account email is not verified.' }),
      }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))

    expect(
      await screen.findByText('Google account email is not verified.')
    ).toBeInTheDocument()
    expect(window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)).toBeNull()
  })

  it('renders GIS button fallback cleanly when browser suppresses One Tap prompt', async () => {
    const renderButtonMock = vi.fn()
    window.google = {
      accounts: {
        id: {
          initialize: vi.fn(),
          prompt: (listener) => {
            listener?.({
              isNotDisplayed: () => true,
              isSkippedMoment: () => false,
            })
          },
          renderButton: renderButtonMock,
        },
      },
    }

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        nonce: 'nonce-fallback',
        expires_at: new Date(Date.now() + 300_000).toISOString(),
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))

    expect(
      await screen.findByText(
        'Browser suppressed the Google One Tap prompt. Click the Sign in with Google button below to continue.'
      )
    ).toBeInTheDocument()
    expect(renderButtonMock).toHaveBeenCalledTimes(1)
  })

  it('shows clear message when VITE_GOOGLE_CLIENT_ID is missing', async () => {
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', '')
    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(
      await screen.findByText(
        'Google Sign-In is not configured (VITE_GOOGLE_CLIENT_ID missing). Use the temporary demo key below if available.'
      )
    ).toBeInTheDocument()
  })

  it('prevents duplicate GIS callbacks for the same nonce and resets guard on a new nonce', async () => {
    let nonceCounter = 0
    let capturedCallback: ((resp: { credential: string }) => void) | undefined

    window.google = {
      accounts: {
        id: {
          initialize: (cfg) => {
            capturedCallback = cfg.callback
          },
          prompt: () => {
            // Simulate duplicate callback invocation for the same GIS attempt
            capturedCallback?.({ credential: 'google.jwt.dup' })
            capturedCallback?.({ credential: 'google.jwt.dup' })
          },
          renderButton: vi.fn(),
        },
      },
    }

    let failFirstAuth = true
    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) => {
        const url = String(input)
      if (url.endsWith('/auth/google/nonce')) {
        nonceCounter += 1
        return {
          ok: true,
          status: 200,
          json: async () => ({
            nonce: `nonce-seq-${nonceCounter}`,
            expires_at: new Date(Date.now() + 300_000).toISOString(),
          }),
        }
      }
      if (url.endsWith('/auth/google')) {
        if (failFirstAuth) {
          failFirstAuth = false
          return {
            ok: false,
            status: 400,
            json: async () => ({ detail: 'Temporary verification failure.' }),
          }
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            access_token: 'fresh_payload.fresh_sig',
            token_type: 'bearer',
            expires_at: new Date(Date.now() + 3_600_000).toISOString(),
            user: {
              subject: 'google-sub-reset',
              email: 'reset.user@example.com',
              name: 'Reset User',
              picture: '',
              auth_type: 'google',
            },
          }),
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

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(
      await screen.findByText('Temporary verification failure.')
    ).toBeInTheDocument()

    // Even though GIS invoked callback twice, /auth/google was called only once
    let authCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith('/auth/google')
    )
    expect(authCalls).toHaveLength(1)
    expect(JSON.parse(String(authCalls[0]?.[1]?.body)).nonce).toBe('nonce-seq-1')

    // Invoking stale callback again out-of-band does not submit another request
    act(() => {
      capturedCallback?.({ credential: 'google.jwt.stale' })
    })
    authCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith('/auth/google')
    )
    expect(authCalls).toHaveLength(1)

    // Clicking Continue with Google again fetches a fresh nonce and resets guard
    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(await screen.findByText('reset.user@example.com')).toBeInTheDocument()

    authCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith('/auth/google')
    )
    expect(authCalls).toHaveLength(2)
    expect(JSON.parse(String(authCalls[1]?.[1]?.body)).nonce).toBe('nonce-seq-2')
  })

  it('renders GIS fallback button into a visible container once and skips duplicate renderButton calls on re-renders', async () => {
    let containerVisibleAtRender = false
    let containerAttachedAtRender = false
    const renderButtonMock = vi.fn((parent: HTMLElement) => {
      containerAttachedAtRender = document.contains(parent)
      containerVisibleAtRender =
        !parent.classList.contains('hidden') &&
        window.getComputedStyle(parent).display !== 'none'
    })

    window.google = {
      accounts: {
        id: {
          initialize: vi.fn(),
          prompt: (listener) => {
            listener?.({
              isNotDisplayed: () => true,
              isSkippedMoment: () => false,
            })
          },
          renderButton: renderButtonMock,
        },
      },
    }

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        nonce: 'nonce-visible',
        expires_at: new Date(Date.now() + 300_000).toISOString(),
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))

    const fallbackContainer = await screen.findByTestId('google-fallback-container')
    expect(fallbackContainer).toBeInTheDocument()
    expect(renderButtonMock).toHaveBeenCalledTimes(1)
    expect(containerAttachedAtRender).toBe(true)
    expect(containerVisibleAtRender).toBe(true)

    // Typing in the demo access key input triggers React re-renders without re-calling renderButton
    const keyInput = screen.getByLabelText('Demo Access Key')
    await user.type(keyInput, 'abc')
    expect(renderButtonMock).toHaveBeenCalledTimes(1)
  })

  it('clears fallback button on HTTP 401 and requests a fresh nonce on retry', async () => {
    let nonceCounter = 0
    let capturedCallback: ((resp: { credential: string }) => void) | undefined

    window.google = {
      accounts: {
        id: {
          initialize: (cfg) => {
            capturedCallback = cfg.callback
          },
          prompt: (listener) => {
            if (nonceCounter === 1) {
              listener?.({
                isNotDisplayed: () => true,
                isSkippedMoment: () => false,
              })
            } else {
              capturedCallback?.({ credential: 'valid.google.jwt.retry' })
            }
          },
          renderButton: vi.fn((parent: HTMLElement) => {
            parent.innerHTML = '<button type="button">Rendered Google Btn</button>'
          }),
        },
      },
    }

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/google/nonce')) {
        nonceCounter += 1
        return {
          ok: true,
          status: 200,
          json: async () => ({
            nonce: `nonce-retry-${nonceCounter}`,
            expires_at: new Date(Date.now() + 300_000).toISOString(),
          }),
        }
      }
      if (url.endsWith('/auth/google')) {
        if (nonceCounter === 1) {
          return {
            ok: false,
            status: 401,
            json: async () => ({ detail: 'Invalid or expired login nonce.' }),
          }
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            access_token: 'retry_payload.retry_sig',
            token_type: 'bearer',
            expires_at: new Date(Date.now() + 3_600_000).toISOString(),
            user: {
              subject: 'google-sub-retry',
              email: 'retry.user@example.com',
              name: 'Retry User',
              picture: '',
              auth_type: 'google',
            },
          }),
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

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(
      await screen.findByTestId('google-fallback-container')
    ).toBeInTheDocument()

    // User clicks fallback and backend returns HTTP 401
    await act(async () => {
      capturedCallback?.({ credential: 'stale.google.jwt' })
    })

    expect(
      await screen.findByText('Invalid or expired login nonce.')
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(
        screen.queryByTestId('google-fallback-container')
      ).not.toBeInTheDocument()
    })

    // Clicking Continue with Google requests a fresh nonce and completes sign-in
    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(await screen.findByText('retry.user@example.com')).toBeInTheDocument()

    const nonceCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith('/auth/google/nonce')
    )
    expect(nonceCalls).toHaveLength(2)
  })

  it('invalidates expired fallback nonce and hides fallback container until user retries', async () => {
    let nonceCounter = 0
    window.google = {
      accounts: {
        id: {
          initialize: vi.fn(),
          prompt: (listener) => {
            listener?.({
              isNotDisplayed: () => true,
              isSkippedMoment: () => false,
            })
          },
          renderButton: vi.fn((parent: HTMLElement) => {
            parent.innerHTML = '<span>GIS Fallback</span>'
          }),
        },
      },
    }

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/google/nonce')) {
        nonceCounter += 1
        return {
          ok: true,
          status: 200,
          json: async () => ({
            nonce: `nonce-exp-${nonceCounter}`,
            expires_at:
              nonceCounter === 1
                ? new Date(Date.now() + 80).toISOString()
                : new Date(Date.now() + 300_000).toISOString(),
          }),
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

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))

    expect(
      await screen.findByTestId('google-fallback-container')
    ).toBeInTheDocument()

    expect(
      await screen.findByText(
        'Your Google sign-in nonce expired. Click Continue with Google to retry.'
      )
    ).toBeInTheDocument()
    expect(
      screen.queryByTestId('google-fallback-container')
    ).not.toBeInTheDocument()

    // Retry fetches a fresh nonce
    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(
      await screen.findByTestId('google-fallback-container')
    ).toBeInTheDocument()
    const nonceCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith('/auth/google/nonce')
    )
    expect(nonceCalls).toHaveLength(2)
  })

  it('parses UTC timestamps identically regardless of local timezone (e.g. IST) and rejects truly expired nonces', async () => {
    const expectedUtcMs = Date.UTC(2026, 11, 14, 15, 3, 11, 470)
    expect(parseUtcTimestampMs('2026-12-14T15:03:11.470Z')).toBe(expectedUtcMs)
    expect(parseUtcTimestampMs('2026-12-14T15:03:11.470+00:00')).toBe(expectedUtcMs)
    expect(parseUtcTimestampMs('2026-12-14T15:03:11.470')).toBe(expectedUtcMs)
    expect(parseUtcTimestampMs('invalid-date')).toBeNaN()

    // Test timezone-naive 5-min future UTC string is NOT treated as 5.5h past in IST
    let capturedCb: ((resp: { credential: string }) => void) | undefined
    const initializeMock = vi.fn((cfg) => {
      capturedCb = cfg.callback
    })
    window.google = {
      accounts: {
        id: {
          initialize: initializeMock,
          prompt: () => {
            capturedCb?.({ credential: 'valid.utc.jwt' })
          },
          renderButton: vi.fn(),
        },
      },
    }

    let nonceReqCount = 0
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/google/nonce')) {
        nonceReqCount += 1
        return {
          ok: true,
          status: 200,
          json: async () => ({
            nonce: `nonce-tz-${nonceReqCount}`,
            // 1st attempt: actually expired nonce -> must be rejected
            // 2nd attempt: naive UTC 5-min future -> must succeed as UTC
            expires_at:
              nonceReqCount === 1
                ? new Date(Date.now() - 10_000).toISOString()
                : new Date(Date.now() + 300_000).toISOString().replace('Z', ''),
          }),
        }
      }
      if (url.endsWith('/auth/google')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            access_token: 'utc_payload.utc_sig',
            token_type: 'bearer',
            expires_at: new Date(Date.now() + 3_600_000).toISOString(),
            user: {
              subject: 'google-sub-utc',
              email: 'ist.user@example.com',
              name: 'IST User',
              picture: '',
              auth_type: 'google',
            },
          }),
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

    // Actually expired nonce rejected cleanly before GIS initialize
    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(
      await screen.findByText(
        'Received an invalid or expired login nonce. Please click Continue with Google to retry.'
      )
    ).toBeInTheDocument()
    expect(initializeMock).not.toHaveBeenCalled()

    // Retry with 5-minute UTC nonce succeeds even without trailing 'Z'
    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    expect(await screen.findByText('ist.user@example.com')).toBeInTheDocument()
    expect(initializeMock).toHaveBeenCalledTimes(1)
  })
})
