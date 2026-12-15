import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { GitMerge, RefreshCw, Search } from 'lucide-react'
import {
  getControlMappings,
  getFrameworkControls,
  getFrameworks,
  UnauthorizedError,
} from '../api'
import type {
  ControlMapping,
  FrameworkControl,
  FrameworkSummary,
} from '../types'
import MappingDetails from './MappingDetails'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  Input,
  Select,
  Skeleton,
} from './ui'
import { useRefreshSignal } from './ui/useRefreshSignal'

interface ControlMappingsViewProps {
  initialControlId?: number | null
  refreshSignal?: number
  onUnauthorized: () => void
}

export default function ControlMappingsView({
  initialControlId = null,
  refreshSignal = 0,
  onUnauthorized,
}: ControlMappingsViewProps) {
  const [frameworks, setFrameworks] = useState<FrameworkSummary[]>([])
  const [controls, setControls] = useState<FrameworkControl[]>([])
  const [catalogLoading, setCatalogLoading] = useState(true)
  const [catalogError, setCatalogError] = useState<string | null>(null)

  const [frameworkFilter, setFrameworkFilter] = useState('all')
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedControlId, setSelectedControlId] = useState<number | null>(
    initialControlId
  )

  const [mappings, setMappings] = useState<ControlMapping[]>([])
  const [mappingsLoading, setMappingsLoading] = useState(false)
  const [mappingsError, setMappingsError] = useState<string | null>(null)

  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized

  useEffect(() => {
    if (initialControlId !== null) {
      setSelectedControlId(initialControlId)
    }
  }, [initialControlId])

  const loadCatalog = useCallback(async () => {
    setCatalogLoading(true)
    setCatalogError(null)
    try {
      const fwList = await getFrameworks()
      setFrameworks(fwList)
      const controlGroups = await Promise.all(
        fwList.map((fw) => getFrameworkControls(fw.code))
      )
      const merged = controlGroups.flat()
      setControls(merged)
      setSelectedControlId((prev) => {
        if (prev !== null && merged.some((c) => c.id === prev)) return prev
        if (
          initialControlId !== null &&
          merged.some((c) => c.id === initialControlId)
        ) {
          return initialControlId
        }
        return merged[0]?.id ?? null
      })
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setCatalogError(
        err instanceof Error
          ? err.message
          : 'Unable to load controls for mapping exploration.'
      )
    } finally {
      setCatalogLoading(false)
    }
  }, [initialControlId])

  useEffect(() => {
    void loadCatalog()
  }, [loadCatalog])

  const loadMappingsFor = useCallback(async (controlId: number) => {
    setMappingsLoading(true)
    setMappingsError(null)
    try {
      const items = await getControlMappings(controlId)
      setMappings(items)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setMappings([])
      setMappingsError(
        err instanceof Error
          ? err.message
          : 'Unable to load control mappings.'
      )
    } finally {
      setMappingsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (selectedControlId !== null) {
      void loadMappingsFor(selectedControlId)
    }
  }, [selectedControlId, loadMappingsFor])

  useRefreshSignal(refreshSignal, () => {
    void loadCatalog()
    if (selectedControlId !== null) {
      void loadMappingsFor(selectedControlId)
    }
  })

  const filteredControls = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return controls.filter((ctrl) => {
      if (
        frameworkFilter !== 'all' &&
        ctrl.framework_code !== frameworkFilter
      ) {
        return false
      }
      if (!query) return true
      return (
        ctrl.code.toLowerCase().includes(query) ||
        ctrl.title.toLowerCase().includes(query) ||
        ctrl.framework_code.toLowerCase().includes(query) ||
        ctrl.description.toLowerCase().includes(query)
      )
    })
  }, [controls, frameworkFilter, searchQuery])

  const selectedControl = useMemo(
    () => controls.find((c) => c.id === selectedControlId) ?? null,
    [controls, selectedControlId]
  )

  const frameworkOptions = [
    { value: 'all', label: 'All Frameworks' },
    ...frameworks.map((fw) => ({
      value: fw.code,
      label: `${fw.code} (${fw.control_count})`,
    })),
  ]

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <Badge variant="cream" className="font-mono tracking-wider">
                ONE PROOF, MANY LAWS
              </Badge>
              <Badge variant="neutral" className="font-mono tabular-nums">
                {controls.length} Indexed Controls
              </Badge>
            </div>
            <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
              Control Mappings
            </h2>
            <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
              Explore cross-framework control equivalences so a single verified
              artifact satisfies overlapping obligations across laws and
              standards.
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={catalogLoading}
            onClick={() => void loadCatalog()}
            leftIcon={
              <RefreshCw
                className={`w-3.5 h-3.5 ${
                  catalogLoading ? 'animate-spin' : ''
                }`}
              />
            }
          >
            Refresh Catalog
          </Button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-8">
            <Input
              aria-label="Search control mappings"
              placeholder="Search source or mapped controls by code, title, or alignment note..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              leftIcon={<Search className="w-4 h-4" />}
            />
          </div>
          <div className="md:col-span-4">
            <Select
              aria-label="Filter catalog by framework"
              value={frameworkFilter}
              onChange={(e) => setFrameworkFilter(e.target.value)}
              options={frameworkOptions}
            />
          </div>
        </div>
      </section>

      {catalogError && <AlertBanner tone="error" message={catalogError} />}

      {catalogLoading && controls.length === 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Skeleton className="h-96 w-full lg:col-span-5" />
          <Skeleton className="h-96 w-full lg:col-span-7" />
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Control Catalog */}
          <Card className="lg:col-span-5">
            <CardHeader
              title="Control Catalog"
              subtitle="Select a control to query its bidirectional cross-framework mappings."
              icon={<GitMerge className="w-4 h-4" />}
              action={
                <Badge variant="neutral" className="font-mono">
                  {filteredControls.length}
                </Badge>
              }
            />

            {filteredControls.length === 0 ? (
              <EmptyState
                icon={<Search className="w-5 h-5" />}
                title="No controls match"
                description="Try another control ID, keyword, or framework filter."
              />
            ) : (
              <ul className="space-y-2 max-h-[32rem] overflow-y-auto pr-1">
                {filteredControls.map((ctrl) => {
                  const isSelected = ctrl.id === selectedControlId
                  return (
                    <li key={ctrl.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedControlId(ctrl.id)}
                        aria-pressed={isSelected}
                        className={`w-full text-left rounded-md p-3 border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                          isSelected
                            ? 'bg-obsidian text-surface border-accent ring-1 ring-accent'
                            : 'bg-pearl text-obsidian border-obsidian/10 hover:border-accent'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-xs font-bold">
                              {ctrl.code}
                            </span>
                            <span
                              className={`text-[11px] font-mono px-1.5 py-0.5 rounded-sm ${
                                isSelected
                                  ? 'bg-accent text-surface'
                                  : 'bg-surface text-obsidian border border-obsidian/10'
                              }`}
                            >
                              {ctrl.framework_code}
                            </span>
                          </div>
                          <span
                            className={`text-[11px] font-mono ${
                              isSelected ? 'text-cream' : 'text-obsidian/55'
                            }`}
                          >
                            {ctrl.evidence_kind}
                          </span>
                        </div>
                        <p
                          className={`text-xs font-medium leading-snug ${
                            isSelected ? 'text-surface/90' : 'text-obsidian'
                          }`}
                        >
                          {ctrl.title}
                        </p>
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </Card>

          {/* Connected Mapping Explorer */}
          <div className="lg:col-span-7">
            <MappingDetails
              sourceControl={selectedControl}
              mappings={mappings}
              loading={mappingsLoading}
              error={mappingsError}
              searchQuery={searchQuery}
              onRetry={() => {
                if (selectedControlId !== null) {
                  void loadMappingsFor(selectedControlId)
                }
              }}
            />
          </div>
        </div>
      )}
    </div>
  )
}
