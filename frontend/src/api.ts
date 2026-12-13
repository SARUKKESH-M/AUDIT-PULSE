import type {
  Approval,
  CheckItem,
  CollectResult,
  Dashboard,
  EvaluateResult,
  LedgerVerifyResponse,
} from './types'

const API_BASE =
  import.meta.env.VITE_API_URL !== undefined
    ? import.meta.env.VITE_API_URL
    : 'http://localhost:8000'

interface ApiErrorBody {
  detail?: string
  error?: string
}

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const url = API_BASE ? `${API_BASE}${path}` : `/api${path}`
  const response = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers ?? {}),
    },
    ...options,
  })

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`
    try {
      const body = (await response.json()) as ApiErrorBody
      if (body.detail) {
        message = body.detail
      }
    } catch {
      // Fallback to status message when response body is not JSON.
    }
    throw new Error(message)
  }

  return (await response.json()) as T
}

export async function getDashboard(): Promise<Dashboard> {
  return apiFetch<Dashboard>('/dashboard')
}

export async function getChecks(runId: string): Promise<CheckItem[]> {
  return apiFetch<CheckItem[]>(`/checks?run_id=${encodeURIComponent(runId)}`)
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
