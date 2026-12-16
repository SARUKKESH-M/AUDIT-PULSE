import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from 'react'
import { Check, Copy, RefreshCw, ShieldCheck, Upload, X } from 'lucide-react'
import {
  getDocumentScanStatus,
  getFrameworkControls,
  getFrameworks,
  parseUtcTimestampMs,
  UnauthorizedError,
  uploadManualEvidence,
} from '../api'
import { FOCUS_RING } from '../styles/tokens'
import type {
  DocumentScanStatus,
  EvidenceUploadResult,
  FrameworkControl,
} from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  Input,
  LoadingIndicator,
  Select,
  StatusPill,
  Textarea,
  type StatusKind,
} from './ui'
import { useDialogFocusTrap } from './ui/useDialogFocusTrap'

export const MAX_MANUAL_UPLOAD_BYTES = 10 * 1024 * 1024

export const ALLOWED_MANUAL_UPLOAD_EXTENSIONS = [
  '.pdf',
  '.docx',
  '.txt',
  '.md',
  '.csv',
  '.json',
  '.png',
  '.jpg',
  '.jpeg',
] as const

export interface ManualUploadModalProps {
  open: boolean
  onClose: () => void
  onUnauthorized: () => void
}

/** Validate selected file presence, allowed extension, non-empty content, and 10 MiB limit. */
export function validateManualUploadFile(file: File | null): string | null {
  if (!file) {
    return 'Please select a document file to upload.'
  }
  const dotIndex = file.name.lastIndexOf('.')
  const ext = dotIndex >= 0 ? file.name.slice(dotIndex).toLowerCase() : ''
  if (
    !ALLOWED_MANUAL_UPLOAD_EXTENSIONS.includes(
      ext as (typeof ALLOWED_MANUAL_UPLOAD_EXTENSIONS)[number]
    )
  ) {
    return 'Unsupported file type. Allowed formats: PDF, DOCX, TXT, MD, CSV, JSON, PNG, JPG, JPEG.'
  }
  if (file.size <= 0) {
    return 'Selected file is empty (0 bytes).'
  }
  if (file.size > MAX_MANUAL_UPLOAD_BYTES) {
    return 'File exceeds the 10 MiB maximum upload limit.'
  }
  return null
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`
}

function formatTimestamp(iso: string | null): string {
  if (!iso) return '—'
  const ms = parseUtcTimestampMs(iso)
  if (Number.isNaN(ms)) return iso
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(ms))
}

function scanStatusPill(
  scanStatus: DocumentScanStatus | null
): { status: StatusKind; label: string } {
  if (!scanStatus) {
    return { status: 'pending', label: 'PENDING SCAN' }
  }
  const outcome = scanStatus.scan_outcome.toLowerCase()
  if (outcome === 'clean') {
    return { status: 'pass', label: 'CLEAN' }
  }
  if (outcome === 'infected') {
    return { status: 'fail', label: 'INFECTED (QUARANTINED)' }
  }
  if (outcome === 'error') {
    return { status: 'error', label: 'SCAN ERROR' }
  }
  if (outcome === 'scanning' || scanStatus.job_status === 'running') {
    return { status: 'active', label: 'SCANNING' }
  }
  return {
    status: 'pending',
    label: outcome ? outcome.toUpperCase() : 'PENDING SCAN',
  }
}

export default function ManualUploadModal({
  open,
  onClose,
  onUnauthorized,
}: ManualUploadModalProps) {
  const titleId = useId()
  const fileInputId = useId()
  const dialogRef = useRef<HTMLDivElement | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  const [documentControls, setDocumentControls] = useState<FrameworkControl[]>(
    []
  )
  const [controlsLoading, setControlsLoading] = useState(false)
  const [controlsError, setControlsError] = useState<string | null>(null)

  const [selectedControlId, setSelectedControlId] = useState('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [runId, setRunId] = useState('')
  const [notes, setNotes] = useState('')

  const [controlError, setControlError] = useState<string | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)

  const [uploadResult, setUploadResult] =
    useState<EvidenceUploadResult | null>(null)
  const [scanStatus, setScanStatus] = useState<DocumentScanStatus | null>(null)
  const [refreshingStatus, setRefreshingStatus] = useState(false)
  const [scanStatusError, setScanStatusError] = useState<string | null>(null)
  const [copiedHash, setCopiedHash] = useState(false)

  const resetFormState = useCallback(() => {
    setSelectedControlId('')
    setSelectedFile(null)
    setRunId('')
    setNotes('')
    setControlError(null)
    setFileError(null)
    setSubmitError(null)
    setUploadResult(null)
    setScanStatus(null)
    setScanStatusError(null)
    setCopiedHash(false)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }, [])

  const handleRequestClose = useCallback(() => {
    if (uploading) return
    onClose()
  }, [uploading, onClose])

  useDialogFocusTrap(open, dialogRef, handleRequestClose)

  const loadDocumentControls = useCallback(async () => {
    setControlsLoading(true)
    setControlsError(null)
    try {
      const frameworks = await getFrameworks()
      const controlGroups = await Promise.all(
        frameworks.map((fw) => getFrameworkControls(fw.code))
      )
      const eligible = controlGroups
        .flat()
        .filter((ctrl) => ctrl.evidence_kind === 'document')
        .sort((a, b) => {
          const fwCmp = a.framework_code.localeCompare(b.framework_code)
          return fwCmp !== 0 ? fwCmp : a.code.localeCompare(b.code)
        })
      setDocumentControls(eligible)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setControlsError(
        err instanceof Error
          ? err.message
          : 'Unable to load compliance document controls.'
      )
    } finally {
      setControlsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!open) {
      resetFormState()
      setControlsError(null)
      return
    }
    void loadDocumentControls()
  }, [open, loadDocumentControls, resetFormState])

  if (!open) {
    return null
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null
    setSelectedFile(file)
    setSubmitError(null)
    setFileError(file ? validateManualUploadFile(file) : null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (uploading) return

    const nextControlError = !selectedControlId
      ? 'Please select a document control.'
      : null
    const nextFileError = validateManualUploadFile(selectedFile)

    setControlError(nextControlError)
    setFileError(nextFileError)
    setSubmitError(null)

    if (nextControlError || nextFileError || !selectedFile) {
      return
    }

    setUploading(true)
    try {
      const result = await uploadManualEvidence({
        file: selectedFile,
        controlId: Number(selectedControlId),
        runId,
        notes,
      })
      setUploadResult(result)
      setScanStatus(null)
      setScanStatusError(null)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setSubmitError(
        err instanceof Error
          ? err.message
          : 'Document upload failed. Please try again.'
      )
    } finally {
      setUploading(false)
    }
  }

  async function handleRefreshScanStatus() {
    if (!uploadResult || refreshingStatus) return
    setRefreshingStatus(true)
    setScanStatusError(null)
    try {
      const latest = await getDocumentScanStatus(uploadResult.document_id)
      setScanStatus(latest)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setScanStatusError(
        err instanceof Error
          ? err.message
          : 'Unable to refresh antivirus scan status.'
      )
    } finally {
      setRefreshingStatus(false)
    }
  }

  async function handleCopyHash(hash: string) {
    try {
      await navigator.clipboard.writeText(hash)
      setCopiedHash(true)
      setTimeout(() => setCopiedHash(false), 1800)
    } catch {
      // Ignore clipboard failure in constrained test environments.
    }
  }

  const pill = scanStatusPill(scanStatus)
  const effectiveLifecycle =
    scanStatus?.lifecycle_status ?? uploadResult?.lifecycle_status ?? 'quarantined'

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
    >
      <div
        className="fixed inset-0 bg-obsidian/55 backdrop-blur-[1px]"
        onClick={handleRequestClose}
        aria-hidden="true"
      />

      <div
        ref={dialogRef}
        tabIndex={-1}
        className="relative z-10 w-full max-w-xl max-h-[90vh] overflow-y-auto rounded-lg bg-surface text-obsidian shadow-elevated border border-obsidian/15 flex flex-col focus:outline-none"
      >
        <div className="px-6 py-4 border-b border-obsidian/10 flex items-start justify-between gap-4 bg-pearl/70">
          <div>
            <h2
              id={titleId}
              className="text-base font-bold text-obsidian font-display"
            >
              Upload Manual Compliance Document
            </h2>
            <p className="text-xs text-obsidian/65 mt-0.5">
              Files are SHA-256 fingerprinted, stored in private quarantine, and
              queued for antivirus scanning.
            </p>
          </div>
          <button
            type="button"
            onClick={handleRequestClose}
            disabled={uploading}
            aria-label="Close upload dialog"
            className={`p-1.5 rounded-md text-obsidian/70 hover:text-obsidian hover:bg-obsidian/10 disabled:opacity-50 ${FOCUS_RING}`}
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          {uploadResult ? (
            <div className="space-y-4">
              <AlertBanner
                tone="success"
                message="Document uploaded to private quarantine and queued for antivirus scanning. Quarantined documents remain separate from promoted evidence until approved."
              />

              {uploadResult.duplicate_detected &&
                uploadResult.duplicate_warning && (
                  <AlertBanner
                    tone="warning"
                    message={uploadResult.duplicate_warning}
                  />
                )}

              {scanStatusError && (
                <AlertBanner tone="error" message={scanStatusError} />
              )}

              <div className="rounded-md border border-obsidian/15 bg-pearl/70 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="accent" className="font-mono">
                      Document #{uploadResult.document_id}
                    </Badge>
                    <Badge variant="neutral" className="font-mono uppercase">
                      {effectiveLifecycle}
                    </Badge>
                  </div>
                  <StatusPill status={pill.status} label={pill.label} />
                </div>

                <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  <div>
                    <dt className="text-obsidian/60 uppercase font-semibold tracking-wider">
                      Control
                    </dt>
                    <dd className="mt-0.5 font-medium text-obsidian">
                      {uploadResult.framework_code} {uploadResult.control_code} —{' '}
                      {uploadResult.control_title}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-obsidian/60 uppercase font-semibold tracking-wider">
                      File
                    </dt>
                    <dd className="mt-0.5 font-medium text-obsidian break-all">
                      {uploadResult.original_filename} (
                      {formatFileSize(uploadResult.file_size_bytes)})
                    </dd>
                  </div>
                  <div>
                    <dt className="text-obsidian/60 uppercase font-semibold tracking-wider">
                      Review State
                    </dt>
                    <dd className="mt-0.5 font-mono text-obsidian">
                      {scanStatus?.review_status ?? 'pending_scan'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-obsidian/60 uppercase font-semibold tracking-wider">
                      Scan Job
                    </dt>
                    <dd className="mt-0.5 font-mono text-obsidian">
                      {scanStatus
                        ? `${scanStatus.job_status ?? 'none'} (attempt ${scanStatus.attempt_count}/${scanStatus.max_attempts})`
                        : 'queued'}
                    </dd>
                  </div>
                </dl>

                <div className="space-y-1 pt-2 border-t border-obsidian/10">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/60">
                      SHA-256 Hash
                    </span>
                    <button
                      type="button"
                      onClick={() => void handleCopyHash(uploadResult.sha256_hash)}
                      className={`inline-flex items-center gap-1 text-[11px] font-semibold text-accent hover:underline ${FOCUS_RING}`}
                    >
                      {copiedHash ? (
                        <>
                          <Check className="w-3 h-3" />
                          Copied
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3" />
                          Copy Hash
                        </>
                      )}
                    </button>
                  </div>
                  <p className="font-mono text-xs text-obsidian break-all bg-surface border border-obsidian/10 rounded px-2.5 py-1.5">
                    {uploadResult.sha256_hash}
                  </p>
                </div>

                {scanStatus && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-2 border-t border-obsidian/10 text-xs">
                    <div>
                      <span className="text-obsidian/60">Promoted: </span>
                      <span className="font-semibold text-obsidian">
                        {scanStatus.promoted ? 'Yes' : 'No (Quarantined)'}
                      </span>
                    </div>
                    <div>
                      <span className="text-obsidian/60">Scan Completed: </span>
                      <span className="font-mono text-obsidian">
                        {formatTimestamp(scanStatus.scan_completed_at)}
                      </span>
                    </div>
                    {scanStatus.scanner_version && (
                      <div className="sm:col-span-2">
                        <span className="text-obsidian/60">Scanner: </span>
                        <span className="font-mono text-obsidian">
                          {scanStatus.scanner_version}
                          {scanStatus.scan_signature
                            ? ` (${scanStatus.scan_signature})`
                            : ''}
                        </span>
                      </div>
                    )}
                    {(scanStatus.scan_error_message ||
                      scanStatus.last_error) && (
                      <div className="sm:col-span-2">
                        <span className="text-obsidian/60">Scan Note: </span>
                        <span className="text-obsidian">
                          {scanStatus.scan_error_message ||
                            scanStatus.last_error}
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={refreshingStatus}
                  onClick={() => void handleRefreshScanStatus()}
                  leftIcon={
                    <RefreshCw
                      className={`w-3.5 h-3.5 ${refreshingStatus ? 'animate-spin' : ''}`}
                    />
                  }
                >
                  {refreshingStatus ? 'Refreshing...' : 'Refresh Scan Status'}
                </Button>

                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={resetFormState}
                  >
                    Upload Another
                  </Button>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    onClick={handleRequestClose}
                  >
                    Done
                  </Button>
                </div>
              </div>
            </div>
          ) : (
            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
              {controlsLoading && (
                <LoadingIndicator label="Loading document-eligible controls..." />
              )}

              {controlsError && (
                <div className="space-y-2">
                  <AlertBanner tone="error" message={controlsError} />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void loadDocumentControls()}
                  >
                    Retry Loading Controls
                  </Button>
                </div>
              )}

              {!controlsLoading &&
                !controlsError &&
                documentControls.length === 0 && (
                  <AlertBanner
                    tone="warning"
                    message="No document controls are available for manual upload."
                  />
                )}

              {submitError && <AlertBanner tone="error" message={submitError} />}

              <Select
                label="Document Control"
                value={selectedControlId}
                disabled={controlsLoading || uploading || documentControls.length === 0}
                error={controlError ?? undefined}
                onChange={(e) => {
                  setSelectedControlId(e.target.value)
                  setControlError(null)
                  setSubmitError(null)
                }}
                helperText="Only controls configured with evidence_kind='document' accept manual uploads."
                options={[
                  { value: '', label: 'Select a document control...' },
                  ...documentControls.map((ctrl) => ({
                    value: String(ctrl.id),
                    label: `${ctrl.framework_code} — ${ctrl.code}: ${ctrl.title}`,
                  })),
                ]}
              />

              <div className="space-y-1.5">
                <label
                  htmlFor={fileInputId}
                  className="block text-xs font-semibold uppercase tracking-wider text-obsidian/80"
                >
                  Document File
                </label>
                <input
                  ref={fileInputRef}
                  id={fileInputId}
                  type="file"
                  disabled={uploading}
                  accept={ALLOWED_MANUAL_UPLOAD_EXTENSIONS.join(',')}
                  aria-invalid={Boolean(fileError) || undefined}
                  onChange={handleFileChange}
                  className={`block w-full rounded-md border bg-pearl text-obsidian text-sm file:mr-3 file:py-2 file:px-3 file:border-0 file:border-r file:border-obsidian/15 file:bg-obsidian/8 file:text-xs file:font-semibold file:text-obsidian hover:file:bg-obsidian/15 ${
                    fileError
                      ? 'border-obsidian ring-1 ring-obsidian/20'
                      : 'border-obsidian/20'
                  } ${FOCUS_RING}`}
                />
                {selectedFile && !fileError && (
                  <p className="text-xs text-obsidian/70 font-mono">
                    Selected: {selectedFile.name} (
                    {formatFileSize(selectedFile.size)})
                  </p>
                )}
                {fileError ? (
                  <p role="alert" className="text-xs font-medium text-obsidian">
                    {fileError}
                  </p>
                ) : (
                  <p className="text-xs text-obsidian/60">
                    Maximum 10 MiB. Accepted: PDF, DOCX, TXT, MD, CSV, JSON, PNG,
                    JPG, JPEG.
                  </p>
                )}
              </div>

              <Input
                label="Audit Run ID (Optional)"
                value={runId}
                disabled={uploading}
                onChange={(e) => setRunId(e.target.value)}
                placeholder="e.g. run-2026-q4"
                helperText="Optional run identifier to associate with this quarantined upload."
              />

              <Textarea
                label="Notes (Optional)"
                value={notes}
                disabled={uploading}
                rows={2}
                maxLength={1000}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Brief context for reviewers (e.g. SOC 2 Type II report period)."
              />

              <div className="rounded-md bg-pearl border border-obsidian/10 px-3 py-2 flex items-start gap-2 text-[11px] text-obsidian/70">
                <ShieldCheck className="w-4 h-4 text-accent shrink-0 mt-0.5" />
                <span>
                  Uploads are quarantined for ClamAV malware scanning and do not
                  immediately mark a control as present or alter compliance
                  scores.
                </span>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={uploading}
                  onClick={handleRequestClose}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={
                    uploading || controlsLoading || documentControls.length === 0
                  }
                  leftIcon={<Upload className="w-3.5 h-3.5" />}
                >
                  {uploading ? 'Uploading...' : 'Upload to Quarantine'}
                </Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
