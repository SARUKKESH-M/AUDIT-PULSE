import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Eye, FolderLock, RefreshCw, Search, Upload } from 'lucide-react'
import {
  getEvidenceList,
  parseUtcTimestampMs,
  UnauthorizedError,
} from '../api'
import type { EvidenceDetail } from '../types'
import EvidenceDetailDrawer from './EvidenceDetailDrawer'
import ManualUploadModal from './ManualUploadModal'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  Input,
  Select,
  Skeleton,
  StatusPill,
  type DataTableColumn,
} from './ui'
import { useRefreshSignal } from './ui/useRefreshSignal'

interface EvidenceCenterViewProps {
  refreshSignal?: number
  onUnauthorized: () => void
}

function formatDateTime(iso: string): string {
  const ms = parseUtcTimestampMs(iso)
  if (Number.isNaN(ms)) return iso
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(ms))
}

function statusToPill(status: string): 'pass' | 'fail' | 'error' {
  if (status === 'present') return 'pass'
  if (status === 'missing') return 'fail'
  return 'error'
}

export default function EvidenceCenterView({
  refreshSignal = 0,
  onUnauthorized,
}: EvidenceCenterViewProps) {
  const [items, setItems] = useState<EvidenceDetail[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [frameworkFilter, setFrameworkFilter] = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<number | null>(
    null
  )
  const [uploadModalOpen, setUploadModalOpen] = useState(false)

  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  const loadEvidence = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const list = await getEvidenceList()
      setItems(list)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setError(
        err instanceof Error ? err.message : 'Unable to load evidence artifacts.'
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadEvidence()
  }, [loadEvidence])

  useRefreshSignal(refreshSignal, loadEvidence)

  const summary = useMemo(() => {
    const present = items.filter((e) => e.status === 'present').length
    const missing = items.filter((e) => e.status === 'missing').length
    const errored = items.filter(
      (e) => e.status !== 'present' && e.status !== 'missing'
    ).length
    const frameworks = Array.from(
      new Set(items.map((e) => e.framework_code))
    ).sort()
    return { present, missing, errored, frameworks }
  }, [items])

  const filteredItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return items.filter((ev) => {
      if (
        frameworkFilter !== 'all' &&
        ev.framework_code !== frameworkFilter
      ) {
        return false
      }
      if (statusFilter !== 'all' && ev.status !== statusFilter) {
        return false
      }
      if (!query) return true
      return (
        String(ev.id).includes(query) ||
        ev.control_code.toLowerCase().includes(query) ||
        ev.control_title.toLowerCase().includes(query) ||
        ev.spec_kind.toLowerCase().includes(query) ||
        ev.source.toLowerCase().includes(query) ||
        ev.detail.toLowerCase().includes(query) ||
        ev.run_id.toLowerCase().includes(query) ||
        ev.content_hash.toLowerCase().includes(query)
      )
    })
  }, [items, frameworkFilter, statusFilter, searchQuery])

  const columns: Array<DataTableColumn<EvidenceDetail>> = [
    {
      key: 'id',
      header: 'ID',
      render: (ev) => (
        <span className="font-mono text-xs font-bold text-obsidian whitespace-nowrap">
          #{ev.id}
        </span>
      ),
    },
    {
      key: 'control',
      header: 'Control & Framework',
      render: (ev) => (
        <div className="space-y-0.5 min-w-[160px]">
          <div className="flex items-center gap-1.5">
            <span className="font-mono text-xs font-bold text-obsidian">
              {ev.control_code}
            </span>
            <Badge variant="neutral">{ev.framework_code}</Badge>
          </div>
          <p className="text-xs text-obsidian/70 line-clamp-1">
            {ev.control_title}
          </p>
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type',
      render: (ev) => (
        <Badge variant="cream" className="font-mono whitespace-nowrap">
          {ev.spec_kind}
        </Badge>
      ),
    },
    {
      key: 'source',
      header: 'Source & Detail',
      render: (ev) => (
        <div className="min-w-[180px] max-w-sm space-y-0.5">
          <p className="font-mono text-xs font-medium text-obsidian truncate">
            {ev.source}
          </p>
          <p className="text-xs text-obsidian/65 line-clamp-1">{ev.detail}</p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (ev) => (
        <StatusPill
          status={statusToPill(ev.status)}
          label={ev.status.toUpperCase()}
        />
      ),
    },
    {
      key: 'hash',
      header: 'SHA-256 Hash',
      render: (ev) => (
        <span
          className="font-mono text-xs text-obsidian/70 whitespace-nowrap"
          title={ev.content_hash}
        >
          {ev.content_hash ? `${ev.content_hash.slice(0, 12)}...` : '—'}
        </span>
      ),
    },
    {
      key: 'collected',
      header: 'Collected',
      render: (ev) => (
        <span
          className="font-mono text-xs text-obsidian/70 whitespace-nowrap"
          title={ev.collected_at}
        >
          {formatDateTime(ev.collected_at)}
        </span>
      ),
    },
    {
      key: 'inspect',
      header: '',
      align: 'right',
      render: (ev) => (
        <Button
          variant="outline"
          size="sm"
          onClick={(e) => {
            e.stopPropagation()
            setSelectedEvidenceId(ev.id)
          }}
          leftIcon={<Eye className="w-3.5 h-3.5" />}
        >
          Inspect
        </Button>
      ),
    },
  ]

  return (
    <div className="space-y-6">
      {/* Header */}
      <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
                Evidence Center
              </h2>
              <Badge variant="accent" className="font-mono tabular-nums">
                {items.length} {items.length === 1 ? 'Artifact' : 'Artifacts'}
              </Badge>
              <Badge variant="success" className="font-mono tabular-nums">
                {summary.present} Present
              </Badge>
              {summary.missing > 0 && (
                <Badge variant="obsidian" className="font-mono tabular-nums">
                  {summary.missing} Missing
                </Badge>
              )}
            </div>
            <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
              Browse SHA-256 fingerprinted repository and policy artifacts
              collected across compliance runs, with direct control
              traceability.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={() => setUploadModalOpen(true)}
              leftIcon={<Upload className="w-3.5 h-3.5" />}
            >
              Upload Document
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={loading}
              onClick={() => void loadEvidence()}
              leftIcon={
                <RefreshCw
                  className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`}
                />
              }
            >
              Reload Evidence
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-6">
            <Input
              aria-label="Search evidence"
              placeholder="Search by ID, control, source, type, detail, run ID, or hash..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              leftIcon={<Search className="w-4 h-4" />}
            />
          </div>
          <div className="md:col-span-3">
            <Select
              aria-label="Filter evidence by framework"
              value={frameworkFilter}
              onChange={(e) => setFrameworkFilter(e.target.value)}
              options={[
                { value: 'all', label: 'All Frameworks' },
                ...summary.frameworks.map((code) => ({
                  value: code,
                  label: code,
                })),
              ]}
            />
          </div>
          <div className="md:col-span-3">
            <Select
              aria-label="Filter evidence by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              options={[
                { value: 'all', label: 'All Statuses' },
                { value: 'present', label: 'Present' },
                { value: 'missing', label: 'Missing' },
                { value: 'error', label: 'Error' },
              ]}
            />
          </div>
        </div>
      </section>

      {error && <AlertBanner tone="error" message={error} />}

      <Card>
        <CardHeader
          title="Collected Evidence Inventory"
          subtitle="Click any artifact row to view SHA-256 hash verification, raw JSON payload, and mapped control traceability."
          icon={<FolderLock className="w-4 h-4" />}
          action={
            <Badge variant="neutral" className="font-mono">
              Showing {filteredItems.length} of {items.length}
            </Badge>
          }
        />

        {loading && items.length === 0 ? (
          <div className="space-y-3">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={filteredItems}
            getRowKey={(ev) => ev.id}
            selectedKey={selectedEvidenceId}
            onRowSelect={(ev) => setSelectedEvidenceId(ev.id)}
            emptyState={
              <EmptyState
                icon={<FolderLock className="w-5 h-5" />}
                title={
                  items.length === 0
                    ? 'No evidence collected yet'
                    : 'No matching evidence artifacts'
                }
                description={
                  items.length === 0
                    ? 'Run an audit collection from Overview or Quick Run Audit to collect SHA-256 verified evidence.'
                    : 'Try adjusting your search query, framework filter, or status selection.'
                }
              />
            }
          />
        )}
      </Card>

      <EvidenceDetailDrawer
        evidenceId={selectedEvidenceId}
        onClose={() => setSelectedEvidenceId(null)}
        onUnauthorized={() => onUnauthorizedRef.current()}
      />

      <ManualUploadModal
        open={uploadModalOpen}
        onClose={() => setUploadModalOpen(false)}
        onUnauthorized={() => {
          setUploadModalOpen(false)
          onUnauthorizedRef.current()
        }}
      />
    </div>
  )
}
