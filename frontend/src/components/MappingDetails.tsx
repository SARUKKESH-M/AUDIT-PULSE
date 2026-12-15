import { ArrowRight, GitMerge } from 'lucide-react'
import type { ControlMapping, FrameworkControl } from '../types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  LoadingIndicator,
  StatusPill,
} from './ui'

interface MappingDetailsProps {
  sourceControl: FrameworkControl | null
  mappings: ControlMapping[]
  loading: boolean
  error: string | null
  searchQuery: string
  onRetry: () => void
}

export default function MappingDetails({
  sourceControl,
  mappings,
  loading,
  error,
  searchQuery,
  onRetry,
}: MappingDetailsProps) {
  if (!sourceControl) {
    return (
      <Card className="h-full">
        <EmptyState
          icon={<GitMerge className="w-5 h-5" />}
          title="Select a source control"
          description="Choose a control from the catalog to inspect its equivalent controls across other compliance frameworks."
        />
      </Card>
    )
  }

  const trimmedQuery = searchQuery.trim().toLowerCase()
  const filteredMappings = trimmedQuery
    ? mappings.filter(
        (m) =>
          m.other_control_code.toLowerCase().includes(trimmedQuery) ||
          m.other_framework_code.toLowerCase().includes(trimmedQuery) ||
          m.other_control_title.toLowerCase().includes(trimmedQuery) ||
          m.note.toLowerCase().includes(trimmedQuery) ||
          m.this_control_code.toLowerCase().includes(trimmedQuery) ||
          sourceControl.title.toLowerCase().includes(trimmedQuery)
      )
    : mappings

  return (
    <Card className="h-full flex flex-col">
      <CardHeader
        eyebrow="Source Control"
        title={`${sourceControl.framework_code} · ${sourceControl.code}`}
        subtitle={sourceControl.title}
        icon={<GitMerge className="w-4 h-4" />}
        action={
          <StatusPill
            status={mappings.length > 0 ? 'verified' : 'pending'}
            label={`${mappings.length} ${
              mappings.length === 1 ? 'Mapping' : 'Mappings'
            }`}
          />
        }
      />

      <div className="rounded-md bg-pearl border border-obsidian/10 p-3.5 mb-5 space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral" className="font-mono">
            {sourceControl.evidence_kind}
          </Badge>
          <Badge variant="cream" className="font-mono">
            Criticality {sourceControl.criticality}
          </Badge>
        </div>
        <p className="text-xs text-obsidian/75 leading-relaxed">
          {sourceControl.description || 'No control description available.'}
        </p>
      </div>

      {error ? (
        <div className="space-y-3">
          <AlertBanner tone="error" message={error} />
          <Button variant="outline" size="sm" onClick={onRetry}>
            Retry loading mappings
          </Button>
        </div>
      ) : loading ? (
        <div className="py-10 flex justify-center">
          <LoadingIndicator label="Loading cross-framework mappings..." />
        </div>
      ) : filteredMappings.length === 0 ? (
        <EmptyState
          icon={<GitMerge className="w-5 h-5" />}
          title={
            mappings.length === 0
              ? 'No mapped equivalents found'
              : 'No mappings match search'
          }
          description={
            mappings.length === 0
              ? 'This control has no cross-framework mappings recorded in the active mapping rule pack.'
              : 'Clear or adjust the search query to see all mapped equivalents for this control.'
          }
          className="my-auto"
        />
      ) : (
        <div className="space-y-3">
          {filteredMappings.map((mapping) => {
            const matchPct = Math.max(
              0,
              Math.min(100, Math.round(mapping.similarity * 100))
            )
            return (
              <article
                key={mapping.mapping_id}
                className="rounded-lg border border-obsidian/15 bg-pearl/70 p-4 space-y-3 transition-colors hover:border-accent"
              >
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="obsidian" className="font-mono">
                      {mapping.this_framework_code} · {mapping.this_control_code}
                    </Badge>
                    <ArrowRight
                      className="w-4 h-4 text-accent shrink-0"
                      aria-hidden="true"
                    />
                    <Badge variant="accent" className="font-mono">
                      {mapping.other_framework_code} ·{' '}
                      {mapping.other_control_code}
                    </Badge>
                  </div>

                  <Badge variant="success" className="font-mono shrink-0">
                    {matchPct}% match
                  </Badge>
                </div>

                <div>
                  <h4 className="text-sm font-bold text-obsidian">
                    {mapping.other_control_title}
                  </h4>
                  <p className="text-xs text-obsidian/75 mt-1 leading-relaxed">
                    {mapping.note || 'No mapping explanation recorded.'}
                  </p>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px] font-mono text-obsidian/60">
                    <span>Equivalence Alignment</span>
                    <span>{matchPct}%</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-surface border border-obsidian/10 overflow-hidden">
                    <div
                      role="progressbar"
                      aria-label={`Equivalence match ${matchPct} percent`}
                      aria-valuenow={matchPct}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      className="h-full rounded-full bg-deepgreen"
                      style={{ width: `${matchPct}%` }}
                    />
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </Card>
  )
}
