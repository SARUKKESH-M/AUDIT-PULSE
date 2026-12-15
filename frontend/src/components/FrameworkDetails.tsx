import { useMemo, useState } from 'react'
import { BookOpen, GitMerge, Search } from 'lucide-react'
import type { FrameworkControl, FrameworkSummary } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  Input,
  Skeleton,
  type DataTableColumn,
} from './ui'

interface FrameworkDetailsProps {
  framework: FrameworkSummary | null
  controls: FrameworkControl[]
  loading: boolean
  error: string | null
  onRetry: () => void
  onOpenMappingForControl?: (controlId: number) => void
}

function criticalityVariant(
  level: number
): 'obsidian' | 'accent' | 'cream' | 'success' {
  if (level >= 5) return 'obsidian'
  if (level >= 4) return 'accent'
  if (level >= 3) return 'cream'
  return 'success'
}

function formatSpecSummary(spec: Record<string, unknown>): string {
  const entries = Object.entries(spec)
  if (entries.length === 0) return 'No specification attributes'
  return entries
    .map(([key, value]) => `${key}: ${String(value)}`)
    .join(' · ')
}

export default function FrameworkDetails({
  framework,
  controls,
  loading,
  error,
  onRetry,
  onOpenMappingForControl,
}: FrameworkDetailsProps) {
  const [controlSearch, setControlSearch] = useState('')

  const filteredControls = useMemo(() => {
    const query = controlSearch.trim().toLowerCase()
    if (!query) return controls
    return controls.filter(
      (ctrl) =>
        ctrl.code.toLowerCase().includes(query) ||
        ctrl.title.toLowerCase().includes(query) ||
        ctrl.description.toLowerCase().includes(query) ||
        ctrl.evidence_kind.toLowerCase().includes(query)
    )
  }, [controls, controlSearch])

  if (!framework) {
    return (
      <Card>
        <EmptyState
          icon={<BookOpen className="w-5 h-5" />}
          title="Select a framework"
          description="Choose a loaded compliance framework above to inspect its controls and evidence specifications."
        />
      </Card>
    )
  }

  const columns: Array<DataTableColumn<FrameworkControl>> = [
    {
      key: 'code',
      header: 'Control ID',
      render: (ctrl) => (
        <span className="font-mono text-xs sm:text-sm font-bold text-obsidian whitespace-nowrap">
          {ctrl.code}
        </span>
      ),
    },
    {
      key: 'title',
      header: 'Control & Requirements',
      render: (ctrl) => (
        <div className="min-w-[220px] max-w-xl space-y-1">
          <p className="text-sm font-semibold text-obsidian leading-snug">
            {ctrl.title}
          </p>
          <p className="text-xs text-obsidian/70 leading-relaxed">
            {ctrl.description || 'No description available.'}
          </p>
          <p className="text-[11px] font-mono text-obsidian/55">
            {formatSpecSummary(ctrl.evidence_spec)}
          </p>
        </div>
      ),
    },
    {
      key: 'evidence_kind',
      header: 'Evidence Type',
      render: (ctrl) => (
        <Badge variant="neutral" className="font-mono whitespace-nowrap">
          {ctrl.evidence_kind}
        </Badge>
      ),
    },
    {
      key: 'criticality',
      header: 'Criticality',
      render: (ctrl) => (
        <Badge
          variant={criticalityVariant(ctrl.criticality)}
          className="font-mono whitespace-nowrap"
        >
          Level {ctrl.criticality}
        </Badge>
      ),
    },
    {
      key: 'action',
      header: '',
      align: 'right',
      render: (ctrl) =>
        onOpenMappingForControl ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => onOpenMappingForControl(ctrl.id)}
            leftIcon={<GitMerge className="w-3.5 h-3.5" />}
          >
            Mappings
          </Button>
        ) : null,
    },
  ]

  return (
    <Card>
      <CardHeader
        eyebrow={`${framework.code} · Version ${framework.version || '—'}`}
        title={framework.name}
        subtitle={
          framework.description || 'Loaded rule pack control specifications.'
        }
        icon={<BookOpen className="w-4 h-4" />}
        action={
          <Badge variant="accent" className="font-mono tabular-nums">
            {controls.length}{' '}
            {controls.length === 1 ? 'Control' : 'Controls'}
          </Badge>
        }
      />

      <div className="mb-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex-1 max-w-md">
          <Input
            aria-label="Search framework controls"
            placeholder="Search controls by ID, title, requirement, or evidence kind..."
            value={controlSearch}
            onChange={(e) => setControlSearch(e.target.value)}
            leftIcon={<Search className="w-4 h-4" />}
          />
        </div>
        <span className="text-xs font-mono text-obsidian/60">
          Showing {filteredControls.length} of {controls.length}
        </span>
      </div>

      {error ? (
        <div className="space-y-3">
          <AlertBanner tone="error" message={error} />
          <Button variant="outline" size="sm" onClick={onRetry}>
            Retry loading controls
          </Button>
        </div>
      ) : loading ? (
        <div className="space-y-3">
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
        </div>
      ) : (
        <DataTable
          columns={columns}
          rows={filteredControls}
          getRowKey={(ctrl) => ctrl.id}
          emptyState={
            <EmptyState
              icon={<Search className="w-5 h-5" />}
              title="No matching controls"
              description={
                controls.length === 0
                  ? 'No controls are loaded for this framework.'
                  : 'No controls match your current search filter.'
              }
            />
          }
        />
      )}
    </Card>
  )
}
