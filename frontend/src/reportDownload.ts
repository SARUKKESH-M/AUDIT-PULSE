import { buildApiUrl, getStoredSessionToken, UnauthorizedError } from './api'

export type ReportFormat = 'csv' | 'pdf'

export interface DownloadedReportMeta {
  format: ReportFormat
  runId: string
  filename: string
  contentType: string
  sizeBytes: number
}

interface ApiErrorBody {
  detail?: string
  error?: string
}

export function parseFilenameFromContentDisposition(
  headerValue: string | null
): string | null {
  if (!headerValue) return null

  // Prefer RFC 5987 filename*=UTF-8''... if present
  const utf8Match = headerValue.match(/filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;]+)/i)
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].trim().replace(/^["']|["']$/g, ''))
      const sanitized = decoded.replace(/[/\\]/g, '_').trim()
      if (sanitized) return sanitized
    } catch {
      // Fall through to standard filename= parsing
    }
  }

  const basicMatch = headerValue.match(/filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\s]+)/i)
  const raw = (basicMatch?.[1] ?? basicMatch?.[2] ?? '').trim()
  if (!raw) return null
  const sanitized = raw.replace(/[/\\]/g, '_').trim()
  return sanitized || null
}

export async function downloadAuthenticatedReport(
  format: ReportFormat,
  runId: string
): Promise<DownloadedReportMeta> {
  const cleanRunId = runId.trim()
  if (!cleanRunId) {
    throw new Error('Select an audit run before exporting a report.')
  }

  const endpoint =
    format === 'csv'
      ? `/reports/audit.csv?run_id=${encodeURIComponent(cleanRunId)}`
      : `/reports/audit.pdf?run_id=${encodeURIComponent(cleanRunId)}`

  const url = buildApiUrl(endpoint)
  const token = getStoredSessionToken()
  const headers: Record<string, string> = {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }

  const response = await fetch(url, {
    method: 'GET',
    headers,
  })

  if (!response.ok) {
    let message =
      response.status === 401
        ? 'Invalid or expired authentication credentials.'
        : `Report export failed with status ${response.status}`
    try {
      const body = (await response.json()) as ApiErrorBody
      if (body.detail) {
        message = body.detail
      }
    } catch {
      // Response body may be empty or non-JSON
    }
    if (response.status === 401) {
      throw new UnauthorizedError(message)
    }
    throw new Error(message)
  }

  const blob = await response.blob()
  const serverFilename = parseFilenameFromContentDisposition(
    response.headers.get('Content-Disposition')
  )
  const fallbackFilename = `auditpulse_${cleanRunId}.${format}`
  const filename = serverFilename ?? fallbackFilename

  const objectUrl = URL.createObjectURL(blob)
  try {
    const link = document.createElement('a')
    link.href = objectUrl
    link.download = filename
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    link.remove()
  } finally {
    URL.revokeObjectURL(objectUrl)
  }

  return {
    format,
    runId: cleanRunId,
    filename,
    contentType:
      blob.type || (format === 'csv' ? 'text/csv' : 'application/pdf'),
    sizeBytes: blob.size,
  }
}
