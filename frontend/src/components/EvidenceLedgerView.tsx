import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowUpDown, Eye, RefreshCw, Search, ShieldCheck } from 'lucide-react'
import {
  getLedgerEntries,
  parseUtcTimestampMs,
  UnauthorizedError,
  verifyLedger,
} from '../api'
import type {
  LedgerEntry,
  LedgerErrorItem,
  LedgerVerifyResponse,
} from '../types'
import LedgerEntryDrawer from './LedgerEntryDrawer'
import LedgerVerificationPanel from './LedgerVerificationPanel'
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

interface EvidenceLedgerViewProps {
  refreshSignal?: number
  onUnauthorized: () => void
}

type SortOrder = 'seq_desc' | 'seq_asc'

function formatDateTime(iso: string): string {
  const ms = parseUtcTimestampMs(iso)
  if (Number.isNaN(ms)) return iso
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(new Date(ms))
}

function shortHash(hash: string): string {
  if (!hash) return 'GENESIS'
  return hash.length > 16 ? `${hash.slice(0, 10)}...${hash.slice(-4)}` : hash
}

export default function EvidenceLedgerView({
  refreshSignal = 0,
  onUnauthorized,
}: EvidenceLedgerViewProps) {
  const [entries, setEntries] = useState<LedgerEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [verification, setVerification] =
    useState<LedgerVerifyResponse | null>(null)
  const [verifying, setVerifying] = useState(false)
  const [verifyError, setVerifyError] = useState<string | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [sortOrder, setSortOrder] = useState<SortOrder>('seq_desc')
  const [selectedSeq, setSelectedSeq] = useState<number | null>(null)

  const verifyingRef = useRef(false)
  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  const loadEntries = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const list = await getLedgerEntries()
      setEntries(list)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setError(
        err instanceof Error ? err.message : 'Unable to load ledger entries.'
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadEntries()
  }, [loadEntries])

  useRefreshSignal(refreshSignal, loadEntries)

  async function handleVerify() {
    if (verifyingRef.current) return
    verifyingRef.current = true
    setVerifying(true)
    setVerifyError(null)
    try {
      const result = await verifyLedger()
      setVerification(result)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setVerifyError(
        err instanceof Error ? err.message : 'Ledger verification failed.'
      )
    } finally {
      verifyingRef.current = false
      setVerifying(false)
    }
  }

  const errorsBySeq = useMemo(() => {
    const map = new Map<number, LedgerErrorItem[]>()
    if (!verification) return map
    for (const err of verification.errors) {
      const list = map.get(err.seq) ?? []
      list.push(err)
      map.set(err.seq, list)
    }
    return map
  }, [verification])

  const payloadTypes = useMemo(
    () => Array.from(new Set(entries.map((e) => e.payload_type))).sort(),
    [entries]
  )

  const filteredAndSortedEntries = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    const filtered = entries.filter((entry) => {
      if (typeFilter !== 'all' && entry.payload_type !== typeFilter) {
        return false
      }
      if (!query) return true
      return (
        String(entry.seq).includes(query) ||
        entry.payload_type.toLowerCase().includes(query) ||
        entry.payload_id.toLowerCase().includes(query) ||
        entry.payload_hash.toLowerCase().includes(query) ||
        entry.leaf_hash.toLowerCase().includes(query) ||
        entry.prev_leaf_hash.toLowerCase().includes(query) ||
        entry.merkle_root.toLowerCase().includes(query)
      )
    })

    return [...filtered].sort((a, b) =>
      sortOrder === 'seq_desc' ? b.seq - a.seq : a.seq - b.seq
    )
  }, [entries, typeFilter, searchQuery, sortOrder])

  const selectedEntry = useMemo(
    () => entries.find((e) => e.seq === selectedSeq) ?? null,
    [entries, selectedSeq]
  )

  const latestEntry = entries.length > 0 ? entries[entries.length - 1] : null

  const columns: Array<DataTableColumn<LedgerEntry>> = [
    {
      key: 'seq',
      header: 'Seq',
      render: (entry) => (
        <span className="font-mono text-xs sm:text-sm font-bold text-obsidian whitespace-nowrap">
          #{entry.seq}
        </span>
      ),
    },
    {
      key: 'type',
      header: 'Event',
      render: (entry) => (
        <div className="space-y-0.5 whitespace-nowrap">
          <Badge variant="accent" className="font-mono">
            {entry.payload_type}
          </Badge>
          <p className="font-mono text-xs text-obsidian/70">
            ID: {entry.payload_id}
          </p>
        </div>
      ),
    },
    {
      key: 'timestamp',
      header: 'Timestamp',
      render: (entry) => (
        <span
          className="font-mono text-xs text-obsidian/75 whitespace-nowrap"
          title={entry.timestamp}
        >
          {formatDateTime(entry.timestamp)}
        </span>
      ),
    },
    {
      key: 'leaf_hash',
      header: 'Entry Hash',
      render: (entry) => (
        <span
          className="font-mono text-xs text-obsidian whitespace-nowrap"
          title={entry.leaf_hash}
        >
          {shortHash(entry.leaf_hash)}
        </span>
      ),
    },
    {
      key: 'prev_hash',
      header: 'Previous Hash',
      render: (entry) => (
        <span
          className="font-mono text-xs text-obsidian/65 whitespace-nowrap"
          title={entry.prev_leaf_hash || 'Genesis entry'}
        >
          {shortHash(entry.prev_leaf_hash)}
        </span>
      ),
    },
    {
      key: 'merkle_root',
      header: 'Merkle Root',
      render: (entry) => (
        <span
          className="font-mono text-xs text-obsidian/75 whitespace-nowrap"
          title={entry.merkle_root}
        >
          {shortHash(entry.merkle_root)}
        </span>
      ),
    },
    {
      key: 'integrity',
      header: 'Integrity',
      render: (entry) => {
        if (!verification) {
          return <Badge variant="neutral">Unverified</Badge>
        }
        const entryErrs = errorsBySeq.get(entry.seq)
        return entryErrs && entryErrs.length > 0 ? (
          <StatusPill status="tampered" label="TAMPERED" />
        ) : (
          <StatusPill status="verified" label="VALID" />
        )
      },
    },
    {
      key: 'inspect',
      header: '',
      align: 'right',
      render: (entry) => (
        <Button
          variant="outline"
          size="sm"
          onClick={(e) => {
            e.stopPropagation()
            setSelectedSeq(entry.seq)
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
                Evidence Ledger
              </h2>
              <Badge variant="neutral" className="font-mono tabular-nums">
                {entries.length} {entries.length === 1 ? 'Entry' : 'Entries'}
              </Badge>
              {latestEntry && (
                <Badge variant="cream" className="font-mono">
                  Head Root: {shortHash(latestEntry.merkle_root)}
                </Badge>
              )}
            </div>
            <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
              Tamper-evident append-only audit log where every evaluation and
              human approval is cryptographically linked and Merkle-rooted.
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={loading}
            onClick={() => void loadEntries()}
            leftIcon={
              <RefreshCw
                className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`}
              />
            }
          >
            Reload Ledger
          </Button>
        </div>
      </section>

      {/* Interactive Verification */}
      <LedgerVerificationPanel
        verification={verification}
        verifying={verifying}
        verifyError={verifyError}
        onVerify={() => void handleVerify()}
      />

      {error && <AlertBanner tone="error" message={error} />}

      {/* Ledger Entries Table */}
      <Card>
        <CardHeader
          title="Ledger Sequence Timeline"
          subtitle="Click any sequence entry to inspect full SHA-256 payload, chain, predecessor, and Merkle hashes."
          icon={<ShieldCheck className="w-4 h-4" />}
          action={
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                setSortOrder((prev) =>
                  prev === 'seq_desc' ? 'seq_asc' : 'seq_desc'
                )
              }
              leftIcon={<ArrowUpDown className="w-3.5 h-3.5" />}
            >
              {sortOrder === 'seq_desc' ? 'Newest First' : 'Oldest First'}
            </Button>
          }
        />

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 mb-5">
          <div className="md:col-span-8">
            <Input
              aria-label="Search ledger entries"
              placeholder="Search by sequence #, event type, payload ID, or SHA-256 hash..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              leftIcon={<Search className="w-4 h-4" />}
            />
          </div>
          <div className="md:col-span-4">
            <Select
              aria-label="Filter ledger by event type"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              options={[
                { value: 'all', label: 'All Event Types' },
                ...payloadTypes.map((t) => ({ value: t, label: t })),
              ]}
            />
          </div>
        </div>

        {loading && entries.length === 0 ? (
          <div className="space-y-3">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={filteredAndSortedEntries}
            getRowKey={(entry) => entry.seq}
            selectedKey={selectedSeq}
            onRowSelect={(entry) => setSelectedSeq(entry.seq)}
            emptyState={
              <EmptyState
                icon={<ShieldCheck className="w-5 h-5" />}
                title={
                  entries.length === 0
                    ? 'Ledger is empty'
                    : 'No matching ledger entries'
                }
                description={
                  entries.length === 0
                    ? 'Entries appear automatically when compliance checks are evaluated or human approvals are recorded.'
                    : 'Adjust your search query or event type filter.'
                }
              />
            }
          />
        )}
      </Card>

      <LedgerEntryDrawer
        entry={selectedEntry}
        entryErrors={
          selectedEntry ? errorsBySeq.get(selectedEntry.seq) ?? [] : []
        }
        verified={verification !== null}
        onClose={() => setSelectedSeq(null)}
      />
    </div>
  )
}
