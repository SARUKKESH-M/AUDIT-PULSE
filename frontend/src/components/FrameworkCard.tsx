import { BookOpen, CheckCircle2 } from 'lucide-react'
import type { FrameworkSummary } from '../types'
import { Badge } from './ui'

interface FrameworkCardProps {
  framework: FrameworkSummary
  selected: boolean
  onSelect: (code: string) => void
}

export default function FrameworkCard({
  framework,
  selected,
  onSelect,
}: FrameworkCardProps) {
  return (
    <button
      type="button"
      onClick={() => onSelect(framework.code)}
      aria-pressed={selected}
      className={`w-full text-left rounded-lg p-5 sm:p-6 border transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent flex flex-col justify-between gap-4 ${
        selected
          ? 'bg-obsidian text-surface border-accent ring-1 ring-accent shadow-elevated'
          : 'bg-surface text-obsidian border-obsidian/12 hover:border-accent shadow-card'
      }`}
    >
      <div className="space-y-3 w-full">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2 flex-wrap">
            <span
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-sm text-xs font-mono font-bold ${
                selected
                  ? 'bg-accent text-surface'
                  : 'bg-obsidian/8 text-obsidian border border-obsidian/10'
              }`}
            >
              {framework.code}
            </span>
            {framework.version && (
              <span
                className={`text-xs font-mono px-2 py-0.5 rounded-sm ${
                  selected
                    ? 'bg-surface/10 text-cream'
                    : 'bg-pearl text-obsidian/70 border border-obsidian/10'
                }`}
              >
                v{framework.version}
              </span>
            )}
          </div>

          {selected ? (
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-cream shrink-0">
              <CheckCircle2 className="w-4 h-4 text-accent" />
              Active
            </span>
          ) : (
            <BookOpen className="w-4 h-4 text-obsidian/45 shrink-0" />
          )}
        </div>

        <div>
          <h3
            className={`font-display text-lg font-bold leading-snug ${
              selected ? 'text-surface' : 'text-obsidian'
            }`}
          >
            {framework.name}
          </h3>
          <p
            className={`text-xs sm:text-sm mt-1.5 leading-relaxed ${
              selected ? 'text-surface/75' : 'text-obsidian/70'
            }`}
          >
            {framework.description || 'No framework description provided.'}
          </p>
        </div>
      </div>

      <div
        className={`pt-3 border-t flex items-center justify-between gap-2 w-full ${
          selected ? 'border-surface/15' : 'border-obsidian/10'
        }`}
      >
        <span
          className={`text-xs font-medium ${
            selected ? 'text-surface/70' : 'text-obsidian/60'
          }`}
        >
          Loaded Rule Pack
        </span>
        <Badge
          variant={selected ? 'cream' : 'neutral'}
          className="font-mono tabular-nums"
        >
          {framework.control_count}{' '}
          {framework.control_count === 1 ? 'control' : 'controls'}
        </Badge>
      </div>
    </button>
  )
}
