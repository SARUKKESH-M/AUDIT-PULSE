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
    entry_count: 2,
    verification_ok: true,
    merkle_root: 'root1234567890abcdef',
    errors: [],
  },
  runs: [],
}

const EVIDENCE_LIST = [
  {
    id: 301,
    source: 'github_mock:acme/sec',
    control_id: 1,
    control_code: 'A.5.1',
    control_title: 'Policies for information security',
    framework_code: 'ISO27001',
    spec_kind: 'file_exists',
    status: 'present',
    content_hash: 'a1b2c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef',
    collected_at: '2026-12-14T15:00:00Z',
    raw: { path: 'SECURITY.md', size_bytes: 2048 },
    detail: 'Found SECURITY.md on default branch.',
    run_id: 'run-ev-1',
  },
  {
    id: 302,
    source: 'github_mock:acme/sec',
    control_id: 2,
    control_code: 'DPDP-6',
    control_title: 'Consent notice',
    framework_code: 'DPDP2023',
    spec_kind: 'document',
    status: 'missing',
    content_hash: '',
    collected_at: '2026-12-14T14:00:00Z',
    raw: { required_doc: 'consent-notice.pdf' },
    detail: 'Document consent-notice.pdf not uploaded.',
    run_id: 'run-ev-2',
  },
]

const LEDGER_ENTRIES = [
  {
    seq: 0,
    timestamp: '2026-12-14T15:00:00+00:00',
    payload_type: 'check',
    payload_id: '101',
    payload_hash: 'phash0000aaaa1111bbbb',
    leaf_hash: 'lhash0000aaaa1111bbbb',
    prev_leaf_hash: '',
    merkle_root: 'mroot0000aaaa1111bbbb',
  },
  {
    seq: 1,
    timestamp: '2026-12-14T15:01:00+00:00',
    payload_type: 'approval',
    payload_id: '55',
    payload_hash: 'phash1111cccc2222dddd',
    leaf_hash: 'lhash1111cccc2222dddd',
    prev_leaf_hash: 'lhash0000aaaa1111bbbb',
    merkle_root: 'mroot1111cccc2222dddd',
  },
]

describe('UI-04C Evidence Center & Evidence Ledger Explorer', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('loads Evidence Center, filters artifacts, inspects detail drawer with copyable SHA-256 hash & traceability, and handles empty/error states', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.session.tok')

    let failEvidenceOnce = true
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-ev',
            email: 'evidence.auditor@example.com',
            name: 'Evidence Auditor',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.endsWith('/evidence')) {
        if (failEvidenceOnce) {
          failEvidenceOnce = false
          return {
            ok: false,
            status: 500,
            json: async () => ({ detail: 'Evidence store error.' }),
          }
        }
        return { ok: true, status: 200, json: async () => EVIDENCE_LIST }
      }
      if (url.endsWith('/evidence/301')) {
        return { ok: true, status: 200, json: async () => EVIDENCE_LIST[0] }
      }
      if (url.endsWith('/controls/1/mappings')) {
        return {
          ok: true,
          status: 200,
          json: async () => [
            {
              mapping_id: 3,
              this_control_id: 1,
              this_control_code: 'A.5.1',
              this_framework_code: 'ISO27001',
              other_control_id: 20,
              other_control_code: 'DPDP-8(5)',
              other_framework_code: 'DPDP2023',
              other_control_title: 'Reasonable security safeguards',
              similarity: 0.9,
              note: 'Mapped security policy',
            },
          ],
        }
      }
      return { ok: true, status: 200, json: async () => DASHBOARD_MINIMAL }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    const writeTextMock = vi
      .spyOn(navigator.clipboard, 'writeText')
      .mockResolvedValue(undefined)

    render(<App />)

    expect(
      await screen.findByText('evidence.auditor@example.com')
    ).toBeInTheDocument()

    // Navigate to Evidence Center -> hits initial error then reloads cleanly
    await user.click(screen.getByRole('button', { name: /Evidence Center/i }))
    expect(await screen.findByText('Evidence store error.')).toBeInTheDocument()
    expect(screen.getByText('No evidence collected yet')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Reload Evidence' }))
    expect(await screen.findByText('2 Artifacts')).toBeInTheDocument()
    expect(
      screen.getByText('Found SECURITY.md on default branch.')
    ).toBeInTheDocument()

    // Search filters artifacts + empty state when no match
    const searchInput = screen.getByLabelText('Search evidence')
    await user.type(searchInput, 'nonexistent-xyz')
    expect(
      screen.getByText('No matching evidence artifacts')
    ).toBeInTheDocument()
    await user.clear(searchInput)
    await user.type(searchInput, 'SECURITY')
    expect(screen.queryByText('DPDP-6')).not.toBeInTheDocument()

    // Open Evidence Detail Drawer for #301
    await user.click(screen.getByRole('button', { name: 'Inspect' }))
    expect(
      await screen.findByText(EVIDENCE_LIST[0].content_hash)
    ).toBeInTheDocument()
    expect(await screen.findByText('DPDP-8(5)')).toBeInTheDocument()

    // Copy SHA-256 content hash
    await user.click(screen.getByRole('button', { name: 'Copy content hash' }))
    expect(writeTextMock).toHaveBeenCalledWith(EVIDENCE_LIST[0].content_hash)
    expect(screen.getByText('Copied')).toBeInTheDocument()

    // Expand Raw Evidence JSON
    await user.click(screen.getByRole('button', { name: 'Raw Evidence JSON' }))
    expect(screen.getByText(/"size_bytes": 2048/)).toBeInTheDocument()
  })

  it('loads Evidence Ledger, inspects entry details, and verifies clean, tampered, error, and duplicate-click states', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'valid.session.tok')

    let verifyMode: 'success' | 'tampered' | 'error' = 'success'

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/auth/me')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subject: 'sub-led',
            email: 'ledger.auditor@example.com',
            name: 'Ledger Auditor',
            picture: '',
            auth_type: 'google',
          }),
        }
      }
      if (url.endsWith('/ledger')) {
        return { ok: true, status: 200, json: async () => LEDGER_ENTRIES }
      }
      if (url.endsWith('/ledger/verify')) {
        if (verifyMode === 'error') {
          return {
            ok: false,
            status: 500,
            json: async () => ({ detail: 'Ledger verification service down.' }),
          }
        }
        if (verifyMode === 'tampered') {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              ok: false,
              entry_count: 2,
              latest_root: 'mroot1111cccc2222dddd',
              errors: [
                {
                  seq: 1,
                  reason: 'leaf hash / chain broken — timestamp or hash was forged',
                },
              ],
            }),
          }
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            ok: true,
            entry_count: 2,
            latest_root: 'mroot1111cccc2222dddd',
            errors: [],
          }),
        }
      }
      return { ok: true, status: 200, json: async () => DASHBOARD_MINIMAL }
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('ledger.auditor@example.com')
    ).toBeInTheDocument()

    // Navigate to Evidence Ledger via Sidebar
    await user.click(
      screen.getByRole('button', { name: /^Evidence Ledger$/i })
    )
    expect(await screen.findByText('2 Entries')).toBeInTheDocument()
    expect(screen.getByText('#0')).toBeInTheDocument()
    expect(screen.getByText('#1')).toBeInTheDocument()

    // Duplicate-click prevention & loading state during Verify Ledger
    let releasePromise!: () => void
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/ledger/verify')) {
        if (verifyMode === 'success') {
          await new Promise<void>((resolve) => {
            releasePromise = resolve
          })
          return {
            ok: true,
            status: 200,
            json: async () => ({
              ok: true,
              entry_count: 2,
              latest_root: 'mroot1111cccc2222dddd',
              errors: [],
            }),
          }
        }
        if (verifyMode === 'tampered') {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              ok: false,
              entry_count: 2,
              latest_root: 'mroot1111cccc2222dddd',
              errors: [
                {
                  seq: 1,
                  reason:
                    'leaf hash / chain broken — timestamp or hash was forged',
                },
              ],
            }),
          }
        }
        return {
          ok: false,
          status: 500,
          json: async () => ({ detail: 'Ledger verification service down.' }),
        }
      }
      if (url.endsWith('/ledger')) {
        return { ok: true, status: 200, json: async () => LEDGER_ENTRIES }
      }
      return { ok: true, status: 200, json: async () => DASHBOARD_MINIMAL }
    })

    const verifyBtn = screen.getByRole('button', { name: 'Verify Ledger' })
    await user.click(verifyBtn)
    await user.click(verifyBtn)
    expect(screen.getByRole('button', { name: 'Verifying...' })).toBeDisabled()
    releasePromise()

    expect(
      await screen.findByText('VERIFICATION PASSED')
    ).toBeInTheDocument()
    expect(screen.getByText('2 Entries Checked')).toBeInTheDocument()
    const verifyCallsAfterSuccess = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith('/ledger/verify')
    )
    expect(verifyCallsAfterSuccess).toHaveLength(1)

    // Verify failed / tampered response
    verifyMode = 'tampered'
    await user.click(screen.getByRole('button', { name: 'Verify Ledger' }))
    expect(
      await screen.findByText('VERIFICATION FAILED')
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'leaf hash / chain broken — timestamp or hash was forged'
      )
    ).toBeInTheDocument()
    expect(screen.getByText('TAMPERED')).toBeInTheDocument()

    // Inspect entry #1 drawer -> shows tamper error + hashes + metadata JSON
    const inspectButtons = screen.getAllByRole('button', { name: 'Inspect' })
    await user.click(inspectButtons[0])
    expect(
      await screen.findByText('Integrity Error on Sequence #1')
    ).toBeInTheDocument()
    expect(screen.getByText('phash1111cccc2222dddd')).toBeInTheDocument()
    await user.click(
      screen.getByRole('button', { name: 'Raw Entry Metadata JSON' })
    )
    expect(screen.getByText(/"payload_id": "55"/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Close panel' }))

    // Verify API error state
    verifyMode = 'error'
    await user.click(screen.getByRole('button', { name: 'Verify Ledger' }))
    expect(
      await screen.findByText(
        'Verification unavailable: Ledger verification service down.'
      )
    ).toBeInTheDocument()

    await waitFor(() => {
      const calls = fetchMock.mock.calls.filter(([u]) =>
        String(u).endsWith('/ledger/verify')
      )
      expect(calls).toHaveLength(3)
    })
  })
})
