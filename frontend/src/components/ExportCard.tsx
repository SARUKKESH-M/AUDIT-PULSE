import { useRef, useState } from 'react'
import { Download, FileSpreadsheet, FileText } from 'lucide-react'
import { UnauthorizedError } from '../api'
import {
  downloadAuthenticatedReport,
  type DownloadedReportMeta,
  type ReportFormat,
} from '../reportDownload'
import { AlertBanner, Badge, Button, Card, CardHeader } from './ui'

interface ExportCardProps {
  format: ReportFormat
  runId: string | null
  frameworkCode?: string
  onUnauthorized: () => void
}

const FORMAT_COPY: Record<
  ReportFormat,
  {
    title: string
    badgeLabel: string
    endpoint: string
    description: string
    includes: string
    buttonLabel: string
  }
> = {
  csv: {
    title: 'CSV Audit Report',
    badgeLabel: 'TEXT/CSV',
    endpoint: '/reports/audit.csv',
    description:
      'Flat tabular evidence package with 18 columns covering control evaluations, risk quantification, approvals, ledger sequence numbers, and SHA-256 evidence hashes.',
    includes: 'Checks, Risk Scores, Approvals, Ledger Seq, Evidence Hashes',
    buttonLabel: 'Export CSV',
  },
  pdf: {
    title: 'PDF Audit Report',
    badgeLabel: 'APPLICATION/PDF',
    endpoint: '/reports/audit.pdf',
    description:
      'Auditor-ready formatted A4 report containing the executive compliance summary, hash-chained ledger verification status, findings table, and failed-control detail blocks.',
    includes: 'Executive Summary, Ledger Proof, Findings Table, Failure Details',
    buttonLabel: 'Export PDF',
  },
}

function formatByteSize(bytes: number): string {
  if (bytes <= 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  return `${(bytes / 1024).toFixed(1)} KB`
}

export default function ExportCard({
  format,
  runId,
  frameworkCode,
  onUnauthorized,
}: ExportCardProps) {
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastDownload, setLastDownload] =
    useState<DownloadedReportMeta | null>(null)

  const lockRef = useRef(false)
  const copy = FORMAT_COPY[format]

  async function handleExport() {
    if (!runId || lockRef.current) return
    lockRef.current = true
    setExporting(true)
    setError(null)
    setLastDownload(null)
    try {
      const meta = await downloadAuthenticatedReport(format, runId)
      setLastDownload(meta)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorized()
        return
      }
      setError(
        err instanceof Error
          ? err.message
          : `Failed to download ${format.toUpperCase()} report.`
      )
    } finally {
      lockRef.current = false
      setExporting(false)
    }
  }

  return (
    <Card className="flex flex-col justify-between h-full">
      <div className="space-y-4">
        <CardHeader
          title={copy.title}
          subtitle={copy.description}
          icon={
            format === 'csv' ? (
              <FileSpreadsheet className="w-4 h-4" />
            ) : (
              <FileText className="w-4 h-4" />
            )
          }
          action={
            <Badge
              variant={format === 'csv' ? 'neutral' : 'accent'}
              className="font-mono"
            >
              {copy.badgeLabel}
            </Badge>
          }
        />

        <div className="rounded-md bg-pearl border border-obsidian/10 p-3 space-y-1.5 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55">
              Endpoint
            </span>
            <code className="font-mono text-[11px] text-obsidian">
              {runId
                ? `GET ${copy.endpoint}?run_id=${runId}`
                : `GET ${copy.endpoint}?run_id=...`}
            </code>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55">
              Included Contents
            </span>
            <span className="text-obsidian/80 text-right">{copy.includes}</span>
          </div>
          {frameworkCode && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-obsidian/55">
                Run Framework
              </span>
              <Badge variant="cream" className="font-mono">
                {frameworkCode}
              </Badge>
            </div>
          )}
        </div>

        {error && (
          <AlertBanner
            tone="error"
            message={error}
            onDismiss={() => setError(null)}
          />
        )}

        {lastDownload && (
          <AlertBanner
            tone="success"
            message={`Downloaded ${lastDownload.filename}${
              lastDownload.sizeBytes > 0
                ? ` (${formatByteSize(lastDownload.sizeBytes)})`
                : ''
            }.`}
            onDismiss={() => setLastDownload(null)}
          />
        )}
      </div>

      <div className="pt-5 mt-5 border-t border-obsidian/10 flex items-center justify-between gap-3">
        <span className="text-xs text-obsidian/60">
          {runId ? `Run ${runId}` : 'No audit run selected'}
        </span>
        <Button
          type="button"
          variant={format === 'pdf' ? 'primary' : 'outline'}
          size="md"
          loading={exporting}
          disabled={!runId || exporting}
          onClick={() => void handleExport()}
          leftIcon={<Download className="w-3.5 h-3.5" />}
        >
          {copy.buttonLabel}
        </Button>
      </div>
    </Card>
  )
}
