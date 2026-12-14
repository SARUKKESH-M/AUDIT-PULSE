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

export const DEMO_KEY_STORAGE_KEY = 'auditpulse_demo_key'

export class UnauthorizedError extends Error {
  constructor(message = 'Invalid or expired demo access key.') {
    super(message)
    this.name = 'UnauthorizedError'
  }
}

export function getStoredDemoKey(): string | null {
  try {
    const raw = window.sessionStorage.getItem(DEMO_KEY_STORAGE_KEY)
    const trimmed = raw?.trim() ?? ''
    return trimmed ? trimmed : null
  } catch {
    return null
  }
}

export function setStoredDemoKey(key: string): void {
  window.sessionStorage.setItem(DEMO_KEY_STORAGE_KEY, key.trim())
}

export function clearStoredDemoKey(): void {
  window.sessionStorage.removeItem(DEMO_KEY_STORAGE_KEY)
}

interface ApiErrorBody {
  detail?: string
  error?: string
}

async function apiFetch<T>(
  path: string,
  options?: RequestInit,
  overrideKey?: string
): Promise<T> {
  const url = API_BASE ? `${API_BASE}${path}` : `/api${path}`
  const token = overrideKey?.trim() || getStoredDemoKey()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }

  if (options?.headers) {
    const extra = new Headers(options.headers)
    extra.forEach((value, key) => {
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
        ? 'Invalid or expired demo access key.'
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

export async function verifyDemoKey(candidateKey: string): Promise<void> {
  await apiFetch<unknown[]>('/frameworks', undefined, candidateKey)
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
