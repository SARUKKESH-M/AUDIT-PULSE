import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  getFrameworks,
  SESSION_TOKEN_STORAGE_KEY,
  uploadManualEvidence,
} from '../../api'
import EvidenceCenterView from '../EvidenceCenterView'

const FRAMEWORKS = [
  {
    id: 1,
    code: 'ISO27001',
    name: 'ISO/IEC 27001:2022',
    version: '2022',
    description: 'Security controls',
    control_count: 2,
  },
  {
    id: 2,
    code: 'DPDP2023',
    name: 'DPDP Act 2023',
    version: '2023',
    description: 'Privacy controls',
    control_count: 1,
  },
]

const ISO_CONTROLS = [
  {
    id: 10,
    framework_code: 'ISO27001',
    code: 'A.5.1',
    title: 'Policies for information security',
    description: 'GitHub file control',
    criticality: 5,
    evidence_kind: 'github_file',
    evidence_spec: { path: 'SECURITY.md' },
    created_at: '2026-12-14T10:00:00Z',
  },
  {
    id: 11,
    framework_code: 'ISO27001',
    code: 'A.5.23',
    title: 'Cloud services security',
    description: 'Cloud security attestation',
    criticality: 4,
    evidence_kind: 'document',
    evidence_spec: { doc_text: 'SOC 2 report' },
    created_at: '2026-12-14T10:00:00Z',
  },
]

const DPDP_CONTROLS = [
  {
    id: 21,
    framework_code: 'DPDP2023',
    code: '§6',
    title: 'Consent and lawful processing',
    description: 'Consent SOP',
    criticality: 5,
    evidence_kind: 'document',
    evidence_spec: { doc_text: 'Consent management procedure' },
    created_at: '2026-12-14T10:00:00Z',
  },
]

const UPLOAD_RESPONSE = {
  document_id: 77,
  original_filename: 'soc2-report.pdf',
  mime_type: 'application/pdf',
  file_size_bytes: 2048,
  sha256_hash:
    'a1b2c3d4e5f678901234567890abcdef1234567890abcdef1234567890abcdef',
  uploaded_at: '2026-12-16T08:00:00Z',
  lifecycle_status: 'quarantined',
  duplicate_detected: false,
  duplicate_warning: null,
  duplicate_of: null,
  control_id: 11,
  control_code: 'A.5.23',
  control_title: 'Cloud services security',
  framework_code: 'ISO27001',
  run_id: 'run-q4',
}

const SCAN_STATUS_CLEAN = {
  document_id: 77,
  control_id: 11,
  control_code: 'A.5.23',
  framework_code: 'ISO27001',
  run_id: 'run-q4',
  sha256_hash: UPLOAD_RESPONSE.sha256_hash,
  file_size_bytes: 2048,
  mime_type: 'application/pdf',
  lifecycle_status: 'quarantined',
  scan_outcome: 'clean',
  review_status: 'pending_review',
  promoted: false,
  evidence_id: null,
  scanner_version: 'ClamAV 1.4.2',
  scan_signature: 'bytecode.cld 2026-12-16',
  scan_error_message: '',
  uploaded_at: '2026-12-16T08:00:00Z',
  scan_started_at: '2026-12-16T08:00:05Z',
  scan_completed_at: '2026-12-16T08:00:12Z',
  job_id: 19,
  job_status: 'completed',
  dispatch_status: 'dispatched',
  attempt_count: 1,
  max_attempts: 3,
  last_error: '',
}

function buildStandardFetchMock(overrides?: {
  isoControls?: typeof ISO_CONTROLS
  dpdpControls?: typeof DPDP_CONTROLS
  uploadHandler?: (init?: RequestInit) => Promise<{
    ok: boolean
    status: number
    json: () => Promise<unknown>
  }>
  scanStatusHandler?: () => Promise<{
    ok: boolean
    status: number
    json: () => Promise<unknown>
  }>
}) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/evidence')) {
      return { ok: true, status: 200, json: async () => [] }
    }
    if (url.endsWith('/frameworks')) {
      return { ok: true, status: 200, json: async () => FRAMEWORKS }
    }
    if (url.endsWith('/frameworks/ISO27001/controls')) {
      return {
        ok: true,
        status: 200,
        json: async () => overrides?.isoControls ?? ISO_CONTROLS,
      }
    }
    if (url.endsWith('/frameworks/DPDP2023/controls')) {
      return {
        ok: true,
        status: 200,
        json: async () => overrides?.dpdpControls ?? DPDP_CONTROLS,
      }
    }
    if (url.endsWith('/evidence/upload')) {
      if (overrides?.uploadHandler) {
        return overrides.uploadHandler(init)
      }
      return { ok: true, status: 201, json: async () => UPLOAD_RESPONSE }
    }
    if (url.endsWith('/evidence/documents/77/scan-status')) {
      if (overrides?.scanStatusHandler) {
        return overrides.scanStatusHandler()
      }
      return { ok: true, status: 200, json: async () => SCAN_STATUS_CLEAN }
    }
    return { ok: false, status: 404, json: async () => ({ detail: 'Not found' }) }
  })
}

describe('M2 Manual Evidence Upload UI', () => {
  beforeEach(() => {
    window.sessionStorage.clear()
    window.sessionStorage.setItem(
      SESSION_TOKEN_STORAGE_KEY,
      'valid.session.token'
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends FormData without forcing Content-Type: application/json while preserving Bearer auth', async () => {
    const fetchMock = buildStandardFetchMock()
    vi.stubGlobal('fetch', fetchMock)

    const file = new File(['%PDF-1.4\n%test'], 'policy.pdf', {
      type: 'application/pdf',
    })
    await uploadManualEvidence({
      file,
      controlId: 11,
      runId: 'run-q4',
      notes: 'Annual attestation',
    })

    const uploadCall = fetchMock.mock.calls.find(([url]) =>
      String(url).endsWith('/evidence/upload')
    )
    expect(uploadCall).toBeDefined()
    const init = uploadCall?.[1] as RequestInit
    expect(init.method).toBe('POST')
    expect(init.body).toBeInstanceOf(FormData)

    const form = init.body as FormData
    expect(form.get('control_id')).toBe('11')
    expect(form.get('run_id')).toBe('run-q4')
    expect(form.get('notes')).toBe('Annual attestation')
    expect(form.get('file')).toBe(file)

    const headers = init.headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer valid.session.token')
    expect(headers['Content-Type']).toBeUndefined()
    expect(headers['content-type']).toBeUndefined()

    // JSON endpoints continue sending Content-Type: application/json
    await getFrameworks()
    const frameworksCall = fetchMock.mock.calls.find(([url]) =>
      String(url).endsWith('/frameworks')
    )
    const jsonHeaders = (frameworksCall?.[1] as RequestInit)
      .headers as Record<string, string>
    expect(jsonHeaders['Content-Type']).toBe('application/json')
  })

  it('uploads a valid document, filters out non-document controls, shows SHA-256 & duplicate warning, and refreshes scan status', async () => {
    const fetchMock = buildStandardFetchMock({
      uploadHandler: async () => ({
        ok: true,
        status: 201,
        json: async () => ({
          ...UPLOAD_RESPONSE,
          duplicate_detected: true,
          duplicate_warning:
            'Duplicate SHA-256 detected for control A.5.23: matches earlier upload #70 (soc2-report.pdf). Separate upload record preserved.',
        }),
      }),
    })
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<EvidenceCenterView onUnauthorized={vi.fn()} />)

    await user.click(screen.getByRole('button', { name: 'Upload Document' }))
    expect(
      await screen.findByRole('dialog', {
        name: 'Upload Manual Compliance Document',
      })
    ).toBeInTheDocument()

    const controlSelect = await screen.findByLabelText('Document Control')
    await waitFor(() => {
      expect(
        screen.getByRole('option', {
          name: /ISO27001 — A\.5\.23: Cloud services security/,
        })
      ).toBeInTheDocument()
    })

    // Non-document controls (github_file) must be excluded
    expect(
      screen.queryByRole('option', { name: /A\.5\.1/ })
    ).not.toBeInTheDocument()
    expect(
      screen.getByRole('option', {
        name: /DPDP2023 — §6: Consent and lawful processing/,
      })
    ).toBeInTheDocument()

    await user.selectOptions(controlSelect, '11')

    const validFile = new File(['%PDF-1.4\n%clean'], 'soc2-report.pdf', {
      type: 'application/pdf',
    })
    await user.upload(screen.getByLabelText('Document File'), validFile)
    await user.type(screen.getByLabelText('Audit Run ID (Optional)'), 'run-q4')
    await user.type(
      screen.getByLabelText('Notes (Optional)'),
      'Q4 vendor SOC 2'
    )

    await user.click(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    )

    expect(
      await screen.findByText(/Document uploaded to private quarantine/i)
    ).toBeInTheDocument()
    expect(screen.getByText('Document #77')).toBeInTheDocument()
    expect(
      screen.getByText(UPLOAD_RESPONSE.sha256_hash)
    ).toBeInTheDocument()
    expect(screen.getByText('PENDING SCAN')).toBeInTheDocument()
    expect(
      screen.getByText(/Duplicate SHA-256 detected for control A\.5\.23/i)
    ).toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Refresh Scan Status' })
    )

    expect(await screen.findByText('CLEAN')).toBeInTheDocument()
    expect(screen.getByText('pending_review')).toBeInTheDocument()
    expect(screen.getByText('No (Quarantined)')).toBeInTheDocument()
    expect(screen.getByText(/ClamAV 1\.4\.2/)).toBeInTheDocument()
  })

  it('rejects unsupported file extensions client-side without calling POST /evidence/upload', async () => {
    const fetchMock = buildStandardFetchMock()
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup({ applyAccept: false })
    render(<EvidenceCenterView onUnauthorized={vi.fn()} />)

    await user.click(screen.getByRole('button', { name: 'Upload Document' }))
    const controlSelect = await screen.findByLabelText('Document Control')
    await waitFor(() => {
      expect(
        screen.getByRole('option', { name: /A\.5\.23/ })
      ).toBeInTheDocument()
    })
    await user.selectOptions(controlSelect, '11')

    const badFile = new File(['MZ...'], 'payload.exe', {
      type: 'application/octet-stream',
    })
    await user.upload(screen.getByLabelText('Document File'), badFile)

    expect(
      screen.getByText(/Unsupported file type\. Allowed formats:/i)
    ).toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    )

    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).endsWith('/evidence/upload')
      )
    ).toBe(false)
  })

  it('rejects files larger than 10 MiB client-side without uploading', async () => {
    const fetchMock = buildStandardFetchMock()
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    render(<EvidenceCenterView onUnauthorized={vi.fn()} />)

    await user.click(screen.getByRole('button', { name: 'Upload Document' }))
    const controlSelect = await screen.findByLabelText('Document Control')
    await waitFor(() => {
      expect(
        screen.getByRole('option', { name: /A\.5\.23/ })
      ).toBeInTheDocument()
    })
    await user.selectOptions(controlSelect, '11')

    const oversizedFile = new File(['%PDF-1.4'], 'oversized.pdf', {
      type: 'application/pdf',
    })
    Object.defineProperty(oversizedFile, 'size', {
      value: 10 * 1024 * 1024 + 1,
    })

    await user.upload(screen.getByLabelText('Document File'), oversizedFile)

    expect(
      screen.getByText('File exceeds the 10 MiB maximum upload limit.')
    ).toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    )

    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).endsWith('/evidence/upload')
      )
    ).toBe(false)
  })

  it('validates missing document control selection and disables upload when no document controls exist', async () => {
    const fetchMock = buildStandardFetchMock()
    vi.stubGlobal('fetch', fetchMock)

    const user = userEvent.setup()
    const { unmount } = render(<EvidenceCenterView onUnauthorized={vi.fn()} />)

    await user.click(screen.getByRole('button', { name: 'Upload Document' }))
    await waitFor(() => {
      expect(
        screen.getByRole('option', { name: /A\.5\.23/ })
      ).toBeInTheDocument()
    })

    const validFile = new File(['hello'], 'policy.txt', { type: 'text/plain' })
    await user.upload(screen.getByLabelText('Document File'), validFile)
    await user.click(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    )

    expect(
      screen.getByText('Please select a document control.')
    ).toBeInTheDocument()
    expect(
      fetchMock.mock.calls.some(([url]) =>
        String(url).endsWith('/evidence/upload')
      )
    ).toBe(false)

    unmount()

    // Now test zero document-eligible controls returned from API
    const noDocControlsFetch = buildStandardFetchMock({
      isoControls: [ISO_CONTROLS[0]], // only github_file
      dpdpControls: [],
    })
    vi.stubGlobal('fetch', noDocControlsFetch)

    render(<EvidenceCenterView onUnauthorized={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Upload Document' }))

    expect(
      await screen.findByText(
        'No document controls are available for manual upload.'
      )
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    ).toBeDisabled()
  })

  it('displays API errors cleanly and invokes onUnauthorized on 401 responses', async () => {
    let mode: 'server-error' | 'unauthorized' = 'server-error'
    const fetchMock = buildStandardFetchMock({
      uploadHandler: async () => {
        if (mode === 'unauthorized') {
          return {
            ok: false,
            status: 401,
            json: async () => ({ detail: 'Session expired.' }),
          }
        }
        return {
          ok: false,
          status: 500,
          json: async () => ({ detail: 'Quarantine storage unavailable.' }),
        }
      },
    })
    vi.stubGlobal('fetch', fetchMock)

    const onUnauthorized = vi.fn()
    const user = userEvent.setup()
    render(<EvidenceCenterView onUnauthorized={onUnauthorized} />)

    await user.click(screen.getByRole('button', { name: 'Upload Document' }))
    const controlSelect = await screen.findByLabelText('Document Control')
    await waitFor(() => {
      expect(
        screen.getByRole('option', { name: /A\.5\.23/ })
      ).toBeInTheDocument()
    })
    await user.selectOptions(controlSelect, '11')

    const validFile = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    await user.upload(screen.getByLabelText('Document File'), validFile)
    await user.click(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    )

    expect(
      await screen.findByText('Quarantine storage unavailable.')
    ).toBeInTheDocument()
    expect(onUnauthorized).not.toHaveBeenCalled()

    mode = 'unauthorized'
    await user.click(
      screen.getByRole('button', { name: 'Upload to Quarantine' })
    )

    await waitFor(() => {
      expect(onUnauthorized).toHaveBeenCalledTimes(1)
    })
  })
})
