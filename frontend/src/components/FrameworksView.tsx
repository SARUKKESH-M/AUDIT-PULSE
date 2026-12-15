import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { BookOpen, RefreshCw, Search } from 'lucide-react'
import {
  getFrameworkControls,
  getFrameworks,
  UnauthorizedError,
} from '../api'
import type { FrameworkControl, FrameworkSummary } from '../types'
import FrameworkCard from './FrameworkCard'
import FrameworkDetails from './FrameworkDetails'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Skeleton,
} from './ui'
import { useRefreshSignal } from './ui/useRefreshSignal'

interface FrameworksViewProps {
  refreshSignal?: number
  onUnauthorized: () => void
  onOpenMappingForControl?: (controlId: number) => void
}

export default function FrameworksView({
  refreshSignal = 0,
  onUnauthorized,
  onOpenMappingForControl,
}: FrameworksViewProps) {
  const [frameworks, setFrameworks] = useState<FrameworkSummary[]>([])
  const [frameworksLoading, setFrameworksLoading] = useState(true)
  const [frameworksError, setFrameworksError] = useState<string | null>(null)
  const [frameworkSearch, setFrameworkSearch] = useState('')

  const [selectedCode, setSelectedCode] = useState<string | null>(null)
  const [controlsByCode, setControlsByCode] = useState<
    Record<string, FrameworkControl[]>
  >({})
  const [controlsLoading, setControlsLoading] = useState(false)
  const [controlsError, setControlsError] = useState<string | null>(null)

  const onUnauthorizedRef = useRef(onUnauthorized)
  onUnauthorizedRef.current = onUnauthorized
  const controlsCacheRef = useRef<Record<string, FrameworkControl[]>>({})

  const loadFrameworks = useCallback(async () => {
    setFrameworksLoading(true)
    setFrameworksError(null)
    try {
      const list = await getFrameworks()
      setFrameworks(list)
      setSelectedCode((prev) =>
        prev && list.some((fw) => fw.code === prev)
          ? prev
          : list[0]?.code ?? null
      )
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setFrameworksError(
        err instanceof Error ? err.message : 'Unable to load frameworks.'
      )
    } finally {
      setFrameworksLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadFrameworks()
  }, [loadFrameworks])

  const loadControlsFor = useCallback(async (code: string, force = false) => {
    if (!force && controlsCacheRef.current[code]) {
      return
    }
    setControlsLoading(true)
    setControlsError(null)
    try {
      const items = await getFrameworkControls(code)
      controlsCacheRef.current = { ...controlsCacheRef.current, [code]: items }
      setControlsByCode(controlsCacheRef.current)
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorizedRef.current()
        return
      }
      setControlsError(
        err instanceof Error
          ? err.message
          : `Unable to load controls for ${code}.`
      )
    } finally {
      setControlsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (selectedCode) {
      void loadControlsFor(selectedCode)
    }
  }, [selectedCode, loadControlsFor])

  useRefreshSignal(refreshSignal, () => {
    void loadFrameworks()
    if (selectedCode) {
      void loadControlsFor(selectedCode, true)
    }
  })

  const filteredFrameworks = useMemo(() => {
    const query = frameworkSearch.trim().toLowerCase()
    if (!query) return frameworks
    return frameworks.filter(
      (fw) =>
        fw.name.toLowerCase().includes(query) ||
        fw.code.toLowerCase().includes(query) ||
        fw.version.toLowerCase().includes(query) ||
        fw.description.toLowerCase().includes(query)
    )
  }, [frameworks, frameworkSearch])

  const selectedFramework = useMemo(
    () => frameworks.find((fw) => fw.code === selectedCode) ?? null,
    [frameworks, selectedCode]
  )

  const totalControlsCount = useMemo(
    () => frameworks.reduce((sum, fw) => sum + fw.control_count, 0),
    [frameworks]
  )

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <section className="rounded-lg bg-surface border border-obsidian/10 shadow-card p-5 sm:p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="font-display text-xl sm:text-2xl font-bold text-obsidian">
                Frameworks
              </h2>
              <Badge variant="accent" className="font-mono tabular-nums">
                {frameworks.length}{' '}
                {frameworks.length === 1 ? 'Framework' : 'Frameworks'}
              </Badge>
              <Badge variant="neutral" className="font-mono tabular-nums">
                {totalControlsCount} Total Controls
              </Badge>
            </div>
            <p className="text-sm text-obsidian/70 max-w-2xl leading-relaxed">
              Manage compliance rule packs, review loaded regulatory controls,
              and inspect automated evidence collection requirements.
            </p>
          </div>

          <Button
            variant="outline"
            size="sm"
            disabled={frameworksLoading}
            onClick={() => void loadFrameworks()}
            leftIcon={
              <RefreshCw
                className={`w-3.5 h-3.5 ${
                  frameworksLoading ? 'animate-spin' : ''
                }`}
              />
            }
          >
            Reload Frameworks
          </Button>
        </div>

        <div className="max-w-md">
          <Input
            aria-label="Search frameworks"
            placeholder="Search frameworks by code, name, version, or scope..."
            value={frameworkSearch}
            onChange={(e) => setFrameworkSearch(e.target.value)}
            leftIcon={<Search className="w-4 h-4" />}
          />
        </div>
      </section>

      {/* Frameworks Grid */}
      {frameworksError && (
        <AlertBanner tone="error" message={frameworksError} />
      )}

      {frameworksLoading && frameworks.length === 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <Skeleton className="h-44 w-full" />
          <Skeleton className="h-44 w-full" />
        </div>
      ) : filteredFrameworks.length === 0 ? (
        <Card>
          <EmptyState
            icon={<BookOpen className="w-5 h-5" />}
            title="No frameworks found"
            description={
              frameworks.length === 0
                ? 'No compliance frameworks are currently loaded in the backend.'
                : 'No loaded frameworks match your search query.'
            }
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {filteredFrameworks.map((fw) => (
            <FrameworkCard
              key={fw.id}
              framework={fw}
              selected={fw.code === selectedCode}
              onSelect={(code) => setSelectedCode(code)}
            />
          ))}
        </div>
      )}

      {/* Selected Framework Details */}
      <FrameworkDetails
        framework={selectedFramework}
        controls={selectedCode ? controlsByCode[selectedCode] ?? [] : []}
        loading={controlsLoading}
        error={controlsError}
        onRetry={() => {
          if (selectedCode) void loadControlsFor(selectedCode, true)
        }}
        onOpenMappingForControl={onOpenMappingForControl}
      />
    </div>
  )
}
