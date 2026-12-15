import { useState } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'
import DemoAccessScreen, { computeGisButtonWidth } from '../DemoAccessScreen'
import Sidebar from '../layout/Sidebar'
import { Badge, Button, SlideOverDrawer, StatusPill } from '../ui'

const DASHBOARD_MIN = {
  status: 'active',
  message: null,
  trust_score: {
    score: 85.0,
    grade: 'A',
    components: {
      compliance: { weight: 0.4, value: 0.9, contribution: 36.0 },
      ledger: { weight: 0.3, value: 1.0, contribution: 30.0 },
      approvals: { weight: 0.2, value: 0.5, contribution: 10.0 },
      freshness: { weight: 0.1, value: 0.9, contribution: 9.0 },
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
    entry_count: 1,
    verification_ok: true,
    merkle_root: 'abc123',
    errors: [],
  },
  runs: [],
}

function DrawerHarness() {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Open Test Drawer
      </button>
      <button type="button">Outside Background Button</button>
      <SlideOverDrawer
        open={open}
        onClose={() => setOpen(false)}
        title="Accessible Drawer"
      >
        <div className="space-y-3">
          <Button type="button">Drawer Action One</Button>
          <Button type="button">Drawer Action Two</Button>
        </div>
      </SlideOverDrawer>
    </div>
  )
}

function MobileSidebarHarness() {
  const [mobileOpen, setMobileOpen] = useState(false)
  return (
    <div>
      <button type="button" onClick={() => setMobileOpen(true)}>
        Open Mobile Menu
      </button>
      <Sidebar
        activeSection="overview"
        onSelectSection={() => {}}
        collapsed={false}
        onToggleCollapse={() => {}}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />
    </div>
  )
}

describe('UI-05 Defect Resolution Regression Tests', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
    delete window.google
  })

  it('DEF-03: traps Tab/Shift+Tab inside SlideOverDrawer, supports Escape, and restores focus to trigger', async () => {
    const user = userEvent.setup()
    render(<DrawerHarness />)

    const trigger = screen.getByRole('button', { name: 'Open Test Drawer' })
    trigger.focus()
    expect(document.activeElement).toBe(trigger)

    await user.click(trigger)
    const closeBtn = await screen.findByRole('button', { name: 'Close panel' })
    const actionOne = screen.getByRole('button', { name: 'Drawer Action One' })
    const actionTwo = screen.getByRole('button', { name: 'Drawer Action Two' })

    // Focus moves inside drawer when opened
    expect(document.activeElement).toBe(closeBtn)

    // Forward Tab cycles within drawer only
    await user.tab()
    expect(document.activeElement).toBe(actionOne)
    await user.tab()
    expect(document.activeElement).toBe(actionTwo)
    await user.tab()
    expect(document.activeElement).toBe(closeBtn)

    // Reverse Shift+Tab wraps cleanly from first back to last
    await user.tab({ shift: true })
    expect(document.activeElement).toBe(actionTwo)

    // Escape closes and restores focus to trigger
    await user.keyboard('{Escape}')
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Accessible Drawer' })
      ).not.toBeInTheDocument()
    })
    expect(document.activeElement).toBe(trigger)
  })

  it('DEF-03: moves focus into mobile Sidebar dialog, traps focus, and restores trigger focus on Escape', async () => {
    const user = userEvent.setup()
    render(<MobileSidebarHarness />)

    const trigger = screen.getByRole('button', { name: 'Open Mobile Menu' })
    await user.click(trigger)

    const mobileDialog = await screen.findByRole('dialog', {
      name: 'Workspace navigation',
    })
    const closeMobileBtn = screen.getByRole('button', {
      name: 'Close navigation menu',
    })
    expect(mobileDialog.contains(document.activeElement)).toBe(true)
    expect(document.activeElement).toBe(closeMobileBtn)

    // Shift+Tab from first control wraps to last item inside mobile drawer
    await user.tab({ shift: true })
    expect(mobileDialog.contains(document.activeElement)).toBe(true)

    // Escape closes and restores focus to mobile trigger
    await user.keyboard('{Escape}')
    await waitFor(() => {
      expect(
        screen.queryByRole('dialog', { name: 'Workspace navigation' })
      ).not.toBeInTheDocument()
    })
    expect(document.activeElement).toBe(trigger)
  })

  it('DEF-04: clamps GIS fallback width between 220px and 320px and updates on container resize without duplicate initialize', async () => {
    expect(computeGisButtonWidth(272)).toBe(272) // ~360x800 inner width
    expect(computeGisButtonWidth(302)).toBe(302) // ~390x844 inner width
    expect(computeGisButtonWidth(480)).toBe(320) // Desktop max
    expect(computeGisButtonWidth(180)).toBe(220) // Safe floor

    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'client-responsive.apps.googleusercontent.com')

    let resizeCallback: (() => void) | null = null
    const disconnectSpy = vi.fn()
    class MockResizeObserver {
      constructor(cb: () => void) {
        resizeCallback = cb
      }
      observe() {}
      disconnect() {
        disconnectSpy()
      }
    }
    vi.stubGlobal('ResizeObserver', MockResizeObserver)

    const initializeMock = vi.fn()
    const renderButtonMock = vi.fn()
    window.google = {
      accounts: {
        id: {
          initialize: initializeMock,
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

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          nonce: 'nonce-resp-1',
          expires_at: new Date(Date.now() + 300_000).toISOString(),
        }),
      })
    )

    const user = userEvent.setup()
    const { unmount } = render(
      <DemoAccessScreen onGoogleSession={vi.fn()} />
    )

    await user.click(screen.getByRole('button', { name: 'Continue with Google' }))
    const container = await screen.findByTestId('google-fallback-container')

    // Simulate 360px mobile viewport (~272px available width)
    Object.defineProperty(container, 'clientWidth', {
      configurable: true,
      value: 272,
    })
    act(() => {
      resizeCallback?.()
    })
    expect(renderButtonMock).toHaveBeenLastCalledWith(
      container,
      expect.objectContaining({ width: 272 })
    )

    // Simulate 390px mobile viewport (~302px available width)
    Object.defineProperty(container, 'clientWidth', {
      configurable: true,
      value: 302,
    })
    act(() => {
      resizeCallback?.()
    })
    expect(renderButtonMock).toHaveBeenLastCalledWith(
      container,
      expect.objectContaining({ width: 302 })
    )

    // GIS initialize stayed single-call despite responsive re-renders
    expect(initializeMock).toHaveBeenCalledTimes(1)

    unmount()
    expect(disconnectSpy).toHaveBeenCalledTimes(1)
  })

  it('DEF-05: uses high-contrast Obsidian text on Badge(accent) & StatusPill(active) and propagates Topbar Refresh to active view without duplicate mount calls', async () => {
    const { container } = render(
      <div>
        <Badge variant="accent">ISO27001</Badge>
        <StatusPill status="active" label="ACTIVE SESSION" />
      </div>
    )
    const badge = screen.getByText('ISO27001')
    expect(badge.className).toContain('text-obsidian')
    expect(badge.className).not.toContain('text-accent')

    const pillText = screen.getByText('ACTIVE SESSION')
    const pill = pillText.parentElement
    expect(pill?.className).toContain('text-obsidian')
    expect(pill?.className).not.toContain('text-accent')
    expect(container.querySelector('.text-accent')).toBeNull()

    // Test Topbar Refresh updating dashboard + currently active Evidence Center once per click
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.tok')
    let evidenceCalls = 0
    let dashboardCalls = 0
    let frameworksCalls = 0

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.endsWith('/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              subject: 'sub-ref',
              email: 'refresh.user@example.com',
              name: 'Refresh Tester',
              picture: '',
              auth_type: 'google',
            }),
          }
        }
        if (url.endsWith('/evidence')) {
          evidenceCalls += 1
          return { ok: true, status: 200, json: async () => [] }
        }
        if (url.endsWith('/frameworks')) {
          frameworksCalls += 1
          return { ok: true, status: 200, json: async () => [] }
        }
        dashboardCalls += 1
        return { ok: true, status: 200, json: async () => DASHBOARD_MIN }
      })
    )

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('refresh.user@example.com')
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Evidence Center$/i }))
    expect(
      await screen.findByRole('heading', { name: 'Evidence Center', level: 2 })
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(evidenceCalls).toBe(1)
    })
    const dashBefore = dashboardCalls

    await user.click(
      screen.getByRole('button', { name: 'Refresh posture and active view' })
    )

    await waitFor(() => {
      expect(evidenceCalls).toBe(2)
      expect(dashboardCalls).toBe(dashBefore + 1)
    })
    expect(frameworksCalls).toBe(0)
  })
})
