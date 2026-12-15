import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../App'
import { SESSION_TOKEN_STORAGE_KEY } from '../../api'
import { parseFilenameFromContentDisposition } from '../../reportDownload'
import type { CheckItem } from '../../types'

const DASHBOARD_REPORT_FIXTURE = {
  status: 'active',
  message: null,
  trust_score: {
    score: 79.5,
    grade: 'B',
    components: {
      compliance: { weight: 0.4, value: 0.75, contribution: 30.0 },
      ledger: { weight: 0.3, value: 1.0, contribution: 30.0 },
      approvals: { weight: 0.2, value: 0.5, contribution: 10.0 },
      freshness: { weight: 0.1, value: 0.95, contribution: 9.5 },
    },
  },
  most_recent_run: {
    run_id: 'run-rep-2',
    framework_code: 'ISO27001',
    collected_at: '2026-12-14T18:00:00Z',
    total: 4,
    passed: 3,
    failed: 1,
    errors: 0,
    compliance_pct: 75.0,
    pending_approvals: 1,
  },
  summary: {
    total_runs: 2,
    total_checks: 6,
    avg_compliance: 62.5,
    critical_risks: 0,
    high_risks: 1,
    medium_risks: 0,
    low_risks: 0,
    pending_approvals: 1,
  },
  risk_breakdown: { critical: 0, high: 1, medium: 0, low: 0 },
  ledger: {
    entry_count: 14,
    verification_ok: true,
    merkle_root: 'ffeeddccbbaa99887766554433221100',
    errors: [],
  },
  runs: [
    {
      run_id: 'run-rep-2',
      framework_code: 'ISO27001',
      collected_at: '2026-12-14T18:00:00Z',
      total: 4,
      passed: 3,
      failed: 1,
      errors: 0,
      compliance_pct: 75.0,
      pending_approvals: 1,
    },
    {
      run_id: 'run-rep-1',
      framework_code: 'DPDP2023',
      collected_at: '2026-12-13T18:00:00Z',
      total: 2,
      passed: 1,
      failed: 1,
      errors: 0,
      compliance_pct: 50.0,
      pending_approvals: 0,
    },
  ],
}

const RUN_2_CHECKS: CheckItem[] = [
  {
    id: 601,
    control_id: 11,
    control_code: 'A.5.1',
    control_title: 'Policies for Information Security',
    framework_code: 'ISO27001',
    evidence_id: 801,
    status: 'pass',
    reason: 'SECURITY.md found.',
    run_id: 'run-rep-2',
    created_at: '2026-12-14T18:00:00Z',
    ledger_seq: 10,
    risk_score: null,
    approval: null,
  },
  {
    id: 602,
    control_id: 12,
    control_code: 'A.8.15',
    control_title: 'Audit Logging and Monitoring Pipeline',
    framework_code: 'ISO27001',
    evidence_id: 802,
    status: 'fail',
    reason: 'Workflow logging configuration not detected.',
    run_id: 'run-rep-2',
    created_at: '2026-12-14T18:01:00Z',
    ledger_seq: 11,
    risk_score: {
      id: 71,
      check_id: 602,
      level: 'high',
      likelihood: 0.6,
      impact: 0.8,
      score: 48.0,
      owner: 'secops-lead',
      due_date: '2026-12-21',
      rationale: 'Missing audit logging control evidence.',
    },
    approval: null,
  },
]

const RUN_1_CHECKS: CheckItem[] = [
  {
    id: 501,
    control_id: 31,
    control_code: 'DPDP-S6',
    control_title: 'Consent Notice and Purpose Limitation',
    framework_code: 'DPDP2023',
    evidence_id: 750,
    status: 'pass',
    reason: 'Privacy notice verified.',
    run_id: 'run-rep-1',
    created_at: '2026-12-13T18:00:00Z',
    ledger_seq: 5,
    risk_score: null,
    approval: null,
  },
  {
    id: 502,
    control_id: 32,
    control_code: 'DPDP-S8',
    control_title: 'Breach Notification Readiness',
    framework_code: 'DPDP2023',
    evidence_id: 751,
    status: 'fail',
    reason: 'Incident escalation playbook missing.',
    run_id: 'run-rep-1',
    created_at: '2026-12-13T18:01:00Z',
    ledger_seq: 6,
    risk_score: {
      id: 70,
      check_id: 502,
      level: 'medium',
      likelihood: 0.6,
      impact: 0.4,
      score: 24.0,
      owner: 'privacy-lead',
      due_date: '2026-12-27',
      rationale: 'Missing incident playbook.',
    },
    approval: {
      id: 19,
      check_id: 502,
      approver: 'dpo@example.com',
      decision: 'approved',
      comment: 'Accepted interim escalation SOP.',
      created_at: '2026-12-13T19:00:00Z',
      ledger_seq: 7,
    },
  },
]

describe('UI-04E Reports & Exports Module', () => {
  const originalCreateObjectURL = URL.createObjectURL
  const originalRevokeObjectURL = URL.revokeObjectURL

  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    URL.createObjectURL = originalCreateObjectURL
    URL.revokeObjectURL = originalRevokeObjectURL
  })

  it('parses RFC 5987 and standard Content-Disposition filenames safely', () => {
    expect(
      parseFilenameFromContentDisposition(
        'attachment; filename=auditpulse_run-1.csv'
      )
    ).toBe('auditpulse_run-1.csv')
    expect(
      parseFilenameFromContentDisposition(
        'attachment; filename="custom/report.pdf"'
      )
    ).toBe('custom_report.pdf')
    expect(
      parseFilenameFromContentDisposition(
        "attachment; filename*=UTF-8''audit%20pulse.pdf"
      )
    ).toBe('audit pulse.pdf')
    expect(parseFilenameFromContentDisposition(null)).toBeNull()
  })

  it('loads Reports dashboard & preview, switches audit runs, and performs authenticated CSV & PDF Blob downloads with duplicate lock and error/401 handling', async () => {
    window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, 'secret.session.tok')

    const downloadedAnchors: Array<{ href: string; download: string }> = []
    const createObjectUrlSpy = vi.fn(() => 'blob:http://localhost/report-1')
    const revokeObjectUrlSpy = vi.fn()
    URL.createObjectURL = createObjectUrlSpy
    URL.revokeObjectURL = revokeObjectUrlSpy

    const originalCreateElement = document.createElement.bind(document)
    vi.spyOn(document, 'createElement').mockImplementation(((
      tagName: string
    ) => {
      const el = originalCreateElement(tagName)
      if (tagName.toLowerCase() === 'a') {
        const anchor = el as HTMLAnchorElement
        anchor.click = vi.fn(() => {
          downloadedAnchors.push({
            href: anchor.href,
            download: anchor.download,
          })
        })
      }
      return el
    }) as typeof document.createElement)

    const reportRequests: Array<{ url: string; authHeader: string | null }> =
      []
    let gatePromise: Promise<void> | null = null
    let reportErrorMode: 'none' | 'server_error' | 'unauthorized' = 'none'

    const fetchMock = vi.fn(
      async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input)
        const headers = new Headers(init?.headers)

        if (url.endsWith('/auth/me')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              subject: 'sub-rep',
              email: 'reports.auditor@example.com',
              name: 'Reports Auditor',
              picture: '',
              auth_type: 'google',
            }),
          }
        }
        if (url.includes('/checks?run_id=run-rep-1')) {
          return { ok: true, status: 200, json: async () => RUN_1_CHECKS }
        }
        if (url.includes('/checks?run_id=run-rep-2')) {
          return { ok: true, status: 200, json: async () => RUN_2_CHECKS }
        }
        if (url.includes('/reports/audit.csv')) {
          reportRequests.push({
            url,
            authHeader: headers.get('Authorization'),
          })
          if (gatePromise) {
            const pending = gatePromise
            gatePromise = null
            await pending
          }
          if (reportErrorMode === 'server_error') {
            return {
              ok: false,
              status: 400,
              json: async () => ({ detail: 'No checks found for requested run.' }),
            }
          }
          const csvBlob = new Blob(['framework,control_code\nISO27001,A.5.1\n'], {
            type: 'text/csv',
          })
          return {
            ok: true,
            status: 200,
            headers: new Headers({
              'Content-Disposition': 'attachment; filename=server_audit_rep2.csv',
            }),
            blob: async () => csvBlob,
          }
        }
        if (url.includes('/reports/audit.pdf')) {
          reportRequests.push({
            url,
            authHeader: headers.get('Authorization'),
          })
          if (reportErrorMode === 'unauthorized') {
            return {
              ok: false,
              status: 401,
              json: async () => ({ detail: 'Session revoked during export.' }),
            }
          }
          const pdfBlob = new Blob(['%PDF-1.4\n'], {
            type: 'application/pdf',
          })
          // Intentionally omit Content-Disposition to verify fallback filename
          return {
            ok: true,
            status: 200,
            headers: new Headers(),
            blob: async () => pdfBlob,
          }
        }
        return {
          ok: true,
          status: 200,
          json: async () => DASHBOARD_REPORT_FIXTURE,
        }
      }
    )
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<App />)

    expect(
      await screen.findByText('reports.auditor@example.com')
    ).toBeInTheDocument()

    // Navigate to Reports
    await user.click(screen.getByRole('button', { name: /^Reports$/i }))
    expect(
      await screen.findByRole('heading', {
        name: 'Reports & Exports',
        level: 2,
      })
    ).toBeInTheDocument()

    // Dashboard summary & preview data rendered for run-rep-2
    expect(
      await screen.findByTestId('report-overview-total-runs')
    ).toHaveTextContent('2')
    expect(screen.getByTestId('report-overview-compliance')).toHaveTextContent(
      '75.0%'
    )
    expect(screen.getAllByText('A.8.15').length).toBeGreaterThanOrEqual(1)
    expect(
      screen.getByText('Workflow logging configuration not detected.')
    ).toBeInTheDocument()

    // CSV export with duplicate-click lock, Bearer token, server filename, and object URL cleanup
    let releaseCsv!: () => void
    gatePromise = new Promise<void>((res) => {
      releaseCsv = res
    })

    const csvBtn = screen.getByRole('button', { name: 'Export CSV' })
    await user.click(csvBtn)
    await user.click(csvBtn)

    await waitFor(() => {
      expect(reportRequests).toHaveLength(1)
    })
    expect(csvBtn).toBeDisabled()
    releaseCsv()

    expect(
      await screen.findByText(/Downloaded server_audit_rep2\.csv/i)
    ).toBeInTheDocument()
    expect(reportRequests[0].url).toContain('/reports/audit.csv?run_id=run-rep-2')
    expect(reportRequests[0].authHeader).toBe('Bearer secret.session.tok')
    expect(createObjectUrlSpy).toHaveBeenCalledTimes(1)
    expect(revokeObjectUrlSpy).toHaveBeenCalledWith(
      'blob:http://localhost/report-1'
    )
    expect(downloadedAnchors[0].download).toBe('server_audit_rep2.csv')

    // Switch audit run to run-rep-1 (DPDP2023)
    await user.selectOptions(
      screen.getByLabelText('Select audit run for export'),
      'run-rep-1'
    )
    await waitFor(() => {
      expect(
        screen.getByTestId('report-overview-compliance')
      ).toHaveTextContent('50.0%')
    })
    expect(await screen.findByText('DPDP-S6')).toBeInTheDocument()

    // PDF export on run-rep-1 without Content-Disposition -> uses safe fallback filename
    const pdfBtn = screen.getByRole('button', { name: 'Export PDF' })
    await user.click(pdfBtn)

    expect(
      await screen.findByText(/Downloaded auditpulse_run-rep-1\.pdf/i)
    ).toBeInTheDocument()
    expect(reportRequests[1].url).toContain('/reports/audit.pdf?run_id=run-rep-1')
    expect(reportRequests[1].authHeader).toBe('Bearer secret.session.tok')
    expect(downloadedAnchors[1].download).toBe('auditpulse_run-rep-1.pdf')
    expect(revokeObjectUrlSpy).toHaveBeenCalledTimes(2)

    // API error handling on CSV export
    reportErrorMode = 'server_error'
    await user.click(csvBtn)
    expect(
      await screen.findByText('No checks found for requested run.')
    ).toBeInTheDocument()

    // 401 Unauthorized handling clears session and returns to Google login screen
    reportErrorMode = 'unauthorized'
    await user.click(pdfBtn)
    expect(
      await screen.findByText(
        'Your session is invalid or expired. Please sign in again.'
      )
    ).toBeInTheDocument()
    expect(
      window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY)
    ).toBeNull()
  })
})
