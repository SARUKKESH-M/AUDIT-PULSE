import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'

const DASHBOARD_MINIMAL = {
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
    merkle_root: '',
    errors: [],
  },
  runs: [],
}

const FRAMEWORKS_FIXTURE = [
  {
    id: 1,
    code: 'ISO27001',
    name: 'ISO/IEC 27001:2022',
    version: '2022',
    description: 'Information security management system Annex A controls.',
    control_count: 2,
  },
  {
    id: 2,
    code: 'DPDP2023',
    name: 'India DPDP Act 2023',
    version: '2023',
    description: 'Digital Personal Data Protection Act statutory obligations.',
    control_count: 1,
  },
]

const ISO_CONTROLS_FIXTURE = [
  {
    id: 10,
    framework_code: 'ISO27001',
    code: 'A.5.1',
    title: 'Policies for information security',
    description: 'Maintain an approved information security policy document.',
    criticality: 5,
    evidence_kind: 'file_exists',
    evidence_spec: { path: 'SECURITY.md' },
    created_at: '2026-12-14T10:00:00Z',
  },
  {
    id: 11,
    framework_code: 'ISO27001',
    code: 'A.8.9',
    title: 'Configuration management',
    description: 'Enforce repository branch protection and review policies.',
    criticality: 4,
    evidence_kind: 'branch_protection',
    evidence_spec: { branch: 'main' },
    created_at: '2026-12-14T10:00:00Z',
  },
]

const DPDP_CONTROLS_FIXTURE = [
  {
    id: 20,
    framework_code: 'DPDP2023',
    code: 'DPDP-8(5)',
    title: 'Reasonable security safeguards',
    description: 'Protect personal data using technical and organizational safeguards.',
    criticality: 5,
    evidence_kind: 'file_exists',
    evidence_spec: { path: 'SECURITY.md' },
    created_at: '2026-12-14T10:00:00Z',
  },
]

describe('UI-04B Frameworks & Control Mappings Modules', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('loads frameworks, switches frameworks, searches controls, and navigates into Control Mappings explorer', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.session.tok')

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-fw',
            email: 'grc.architect@example.com',
            name: 'GRC Architect',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.endsWith('/frameworks')) {
        return { ok: true, status: 200, json: async () => FRAMEWORKS_FIXTURE }
      }
      if (url.endsWith('/frameworks/ISO27001/controls')) {
        return { ok: true, status: 200, json: async () => ISO_CONTROLS_FIXTURE }
      }
      if (url.endsWith('/frameworks/DPDP2023/controls')) {
        return { ok: true, status: 200, json: async () => DPDP_CONTROLS_FIXTURE }
      }
      if (url.endsWith('/controls/10/mappings')) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              mapping_id: 1,
              this_control_id: 10,
              this_control_code: 'A.5.1',
              this_framework_code: 'ISO27001',
              other_control_id: 20,
              other_control_code: 'DPDP-8(5)',
              other_framework_code: 'DPDP2023',
              other_control_title: 'Reasonable security safeguards',
              similarity: 0.92,
              note: 'Security policy documentation satisfies safeguard baseline.',
            },
          ],
        }
      }
      if (url.endsWith('/controls/11/mappings')) {
        return { ok: true, status: 200, json: async () => [] }
      }
      return { ok: true, status: 200, json: async () => DASHBOARD_MINIMAL }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('grc.architect@example.com')
    ).toBeInTheDocument()

    // Navigate to Frameworks module
    await user.click(screen.getByRole('button', { name: /^Frameworks$/i }))
    expect(
      await screen.findByRole('button', { name: /ISO\/IEC 27001:2022/i })
    ).toBeInTheDocument()
    expect(
      screen.getAllByText(
        'Information security management system Annex A controls.'
      ).length
    ).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('2 Frameworks')).toBeInTheDocument()
    expect(screen.getByText('3 Total Controls')).toBeInTheDocument()

    // Initial ISO27001 controls loaded
    expect(await screen.findByText('Configuration management')).toBeInTheDocument()

    // Search controls inside selected framework
    const controlSearch = screen.getByLabelText('Search framework controls')
    await user.type(controlSearch, 'Configuration')
    expect(
      screen.queryByText('Policies for information security')
    ).not.toBeInTheDocument()
    expect(screen.getByText('Configuration management')).toBeInTheDocument()
    await user.clear(controlSearch)

    // Switch framework card to DPDP2023
    await user.click(
      screen.getByRole('button', { name: /India DPDP Act 2023/i })
    )
    expect(
      await screen.findByText('Reasonable security safeguards')
    ).toBeInTheDocument()

    // Search framework list
    const fwSearch = screen.getByLabelText('Search frameworks')
    await user.type(fwSearch, 'DPDP')
    expect(
      screen.queryByRole('button', { name: /ISO\/IEC 27001:2022/i })
    ).not.toBeInTheDocument()
    await user.clear(fwSearch)

    // Switch back to ISO27001 and jump directly from A.5.1 into Control Mappings
    await user.click(
      screen.getByRole('button', { name: /ISO\/IEC 27001:2022/i })
    )
    expect(
      await screen.findByText('Policies for information security')
    ).toBeInTheDocument()

    const mappingButtons = screen.getAllByRole('button', { name: 'Mappings' })
    await user.click(mappingButtons[0])

    // Verify Control Mappings explorer loaded ONE PROOF, MANY LAWS + mapping details
    expect(await screen.findByText('ONE PROOF, MANY LAWS')).toBeInTheDocument()
    expect(await screen.findByText('92% match')).toBeInTheDocument()
    expect(
      screen.getByText('Security policy documentation satisfies safeguard baseline.')
    ).toBeInTheDocument()

    // Select a control with zero mappings (A.8.9 -> id 11) -> shows clean empty state
    await user.click(
      screen.getByRole('button', { name: /A\.8\.9/i })
    )
    expect(
      await screen.findByText('No mapped equivalents found')
    ).toBeInTheDocument()
  })

  it('shows clean error state and retry when frameworks or mappings API fails', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.session.tok')

    let failFrameworks = true
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-err',
            email: 'err.test@example.com',
            name: 'Err Tester',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.endsWith('/frameworks')) {
        if (failFrameworks) {
          failFrameworks = false
          return {
            ok: false,
            status: 500,
            json: async () => ({ detail: 'Frameworks service unavailable.' }),
          }
        }
        return { ok: true, status: 200, json: async () => FRAMEWORKS_FIXTURE }
      }
      if (url.endsWith('/frameworks/ISO27001/controls')) {
        return { ok: true, status: 200, json: async () => ISO_CONTROLS_FIXTURE }
      }
      if (url.endsWith('/frameworks/DPDP2023/controls')) {
        return { ok: true, status: 200, json: async () => DPDP_CONTROLS_FIXTURE }
      }
      return { ok: true, status: 200, json: async () => DASHBOARD_MINIMAL }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('err.test@example.com')
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Frameworks$/i }))
    expect(
      await screen.findByText('Frameworks service unavailable.')
    ).toBeInTheDocument()
    expect(screen.getByText('No frameworks found')).toBeInTheDocument()

    // Reload recovers cleanly
    await user.click(screen.getByRole('button', { name: 'Reload Frameworks' }))
    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: /ISO\/IEC 27001:2022/i })
      ).toBeInTheDocument()
    })
  })
})
