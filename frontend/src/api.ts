import type {
  Approval,
  AuthSessionResponse,
  AuthUser,
  CheckItem,
  CollectResult,
  ControlMapping,
  Dashboard,
  DocumentScanStatus,
  DriftReport,
  EvaluateResult,
  EvidenceDetail,
  EvidenceUploadResult,
  FrameworkControl,
  FrameworkSummary,
  GoogleNonceResponse,
  LedgerEntry,
  LedgerVerifyResponse,
  LogoutResponse,
} from './types'

const API_BASE =
  import.meta.env.VITE_API_URL !== undefined
    ? import.meta.env.VITE_API_URL
    : 'http://localhost:8000'

export function buildApiUrl(path: string): string {
  return API_BASE ? `${API_BASE}${path}` : `/api${path}`
}

export const SESSION_TOKEN_STORAGE_KEY = 'auditpulse_session_token'

export function getGoogleClientId(): string {
  return (import.meta.env.VITE_GOOGLE_CLIENT_ID ?? '').trim()
}

const ISO_NAIVE_DATETIME_RE =
  /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/
const ISO_TZ_SUFFIX_RE = /(?:[zZ]|[+-]\d{2}:?\d{2})$/

export function parseUtcTimestampMs(value: string): number {
  const trimmed = value.trim()
  if (!trimmed) {
    return Number.NaN
  }
  if (ISO_TZ_SUFFIX_RE.test(trimmed)) {
    return Date.parse(trimmed)
  }
  if (ISO_NAIVE_DATETIME_RE.test(trimmed)) {
    return Date.parse(`${trimmed.replace(' ', 'T')}Z`)
  }
  return Number.NaN
}

export class UnauthorizedError extends Error {
  constructor(message = 'Invalid or expired session.') {
    super(message)
    this.name = 'UnauthorizedError'
  }
}

export function getStoredSessionToken(): string | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_TOKEN_STORAGE_KEY)
    const trimmed = raw?.trim() ?? ''
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function setStoredSessionToken(token: string): void {
  window.sessionStorage.setItem(SESSION_TOKEN_STORAGE_KEY, token.trim())
}

export function clearStoredSessionToken(): void {
  window.sessionStorage.removeItem(SESSION_TOKEN_STORAGE_KEY)
}

interface ApiErrorBody {
  detail?: string
  error?: string
}

async function apiFetch<T>(
  path: string,
  options?: RequestInit,
  overrideKey?: string,
  skipAuth?: boolean
): Promise<T> {
  const url = buildApiUrl(path)
  const token = skipAuth ? null : overrideKey?.trim() || getStoredSessionToken()
  const isFormData =
    typeof FormData !== 'undefined' && options?.body instanceof FormData
  const headers: Record<string, string> = {
    ...(!isFormData ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }

  if (options?.headers) {
    const extra = new Headers(options.headers)
    extra.forEach((value, key) => {
      // Never force a static Content-Type on FormData; fetch must set the boundary.
      if (isFormData && key.toLowerCase() === 'content-type') {
        return
      }
      headers[key] = value
    })
  }

  const response = await fetch(url, {
    ...options,
    headers,
  })

  if (!response.ok) {
    let message =
      response.status === 401
        ? 'Invalid or expired authentication credentials.'
        : `Request failed with status ${response.status}`
    try {
      const body = (await response.json()) as ApiErrorBody
      if (body.detail) {
        message = body.detail
      }
    } catch {
      // Fallback to status message when response body is not JSON.
    }
    if (response.status === 401) {
      throw new UnauthorizedError(message)
    }
    throw new Error(message)
  }

  return (await response.json()) as T
}

export async function fetchGoogleNonce(): Promise<GoogleNonceResponse> {
  return apiFetch<GoogleNonceResponse>('/auth/google/nonce', undefined, undefined, true)
}

export async function loginWithGoogle(
  idToken: string,
  nonce: string
): Promise<AuthSessionResponse> {
  return apiFetch<AuthSessionResponse>(
    '/auth/google',
    {
      method: 'POST',
      body: JSON.stringify({ id_token: idToken, nonce }),
    },
    undefined,
    true
  )
}

export async function getCurrentUser(): Promise<AuthUser> {
  return apiFetch<AuthUser>('/auth/me')
}

export async function logoutSession(): Promise<LogoutResponse> {
  return apiFetch<LogoutResponse>('/auth/logout', { method: 'POST' })
}

export async function getDashboard(): Promise<Dashboard> {
  return apiFetch<Dashboard>('/dashboard')
}

export async function getChecks(runId?: string): Promise<CheckItem[]> {
  const query = runId ? `?run_id=${encodeURIComponent(runId)}` : ''
  return apiFetch<CheckItem[]>(`/checks${query}`)
}

export async function approveCheck(
  checkId: number,
  approver: string,
  decision: 'approved' | 'rejected',
  comment: string
): Promise<Approval> {
  return apiFetch<Approval>(`/checks/${checkId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ approver, decision, comment }),
  })
}

export async function collectEvidence(
  repo: string,
  frameworkCode: string
): Promise<CollectResult> {
  return apiFetch<CollectResult>('/evidence/collect', {
    method: 'POST',
    body: JSON.stringify({ repo, framework_code: frameworkCode }),
  })
}

export async function evaluateChecks(runId: string): Promise<EvaluateResult> {
  return apiFetch<EvaluateResult>('/checks/evaluate', {
    method: 'POST',
    body: JSON.stringify({ run_id: runId }),
  })
}

export async function verifyLedger(): Promise<LedgerVerifyResponse> {
  return apiFetch<LedgerVerifyResponse>('/ledger/verify')
}

export async function getLedgerEntries(): Promise<LedgerEntry[]> {
  return apiFetch<LedgerEntry[]>('/ledger')
}

export async function getEvidenceList(filters?: {
  run_id?: string
  framework_code?: string
}): Promise<EvidenceDetail[]> {
  const params = new URLSearchParams()
  if (filters?.run_id) params.set('run_id', filters.run_id)
  if (filters?.framework_code) params.set('framework_code', filters.framework_code)
  const query = params.toString()
  return apiFetch<EvidenceDetail[]>(query ? `/evidence?${query}` : '/evidence')
}

export async function getEvidenceDetail(
  evidenceId: number
): Promise<EvidenceDetail> {
  return apiFetch<EvidenceDetail>(`/evidence/${evidenceId}`)
}

export interface UploadManualEvidenceInput {
  file: File
  controlId: number
  runId?: string
  notes?: string
}

/** Upload a manual compliance document into private M2/M3 quarantine. */
export async function uploadManualEvidence({
  file,
  controlId,
  runId,
  notes,
}: UploadManualEvidenceInput): Promise<EvidenceUploadResult> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('control_id', String(controlId))
  const cleanRunId = runId?.trim()
  if (cleanRunId) {
    formData.append('run_id', cleanRunId)
  }
  const cleanNotes = notes?.trim()
  if (cleanNotes) {
    formData.append('notes', cleanNotes)
  }

  return apiFetch<EvidenceUploadResult>('/evidence/upload', {
    method: 'POST',
    body: formData,
  })
}

/** Fetch sanitized antivirus scan and review status for a quarantined document. */
export async function getDocumentScanStatus(
  documentId: number
): Promise<DocumentScanStatus> {
  return apiFetch<DocumentScanStatus>(
    `/evidence/documents/${documentId}/scan-status`
  )
}

export async function getControlMappings(
  controlId: number
): Promise<ControlMapping[]> {
  return apiFetch<ControlMapping[]>(`/controls/${controlId}/mappings`)
}

export async function getDriftReport(
  runA: string,
  runB: string
): Promise<DriftReport> {
  const params = new URLSearchParams({ run_a: runA, run_b: runB })
  return apiFetch<DriftReport>(`/drift?${params.toString()}`)
}

export async function getFrameworks(): Promise<FrameworkSummary[]> {
  return apiFetch<FrameworkSummary[]>('/frameworks')
}

export async function getFrameworkControls(
  frameworkCode: string
): Promise<FrameworkControl[]> {
  return apiFetch<FrameworkControl[]>(
    `/frameworks/${encodeURIComponent(frameworkCode)}/controls`
  )
}
