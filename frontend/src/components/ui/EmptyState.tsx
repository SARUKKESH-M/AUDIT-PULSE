import type { ReactNode } from 'react'

export interface EmptyStateProps {
  icon?: ReactNode
  title: string
  description?: string
  action?: ReactNode
  className?: string
}

export default function EmptyState({
  icon,
  title,
  description,
  action,
  className = '',
}: EmptyStateProps) {
  return (
    <div
      className={`rounded-lg border border-dashed border-obsidian/20 bg-pearl/70 px-6 py-8 text-center flex flex-col items-center justify-center gap-2.5 ${className}`}
    >
      {icon && (
        <div
          className="w-10 h-10 rounded-full bg-cream text-obsidian flex items-center justify-center"
          aria-hidden="true"
        >
          {icon}
        </div>
      )}
      <h3 className="text-sm font-semibold text-obsidian">{title}</h3>
      {description && (
        <p className="text-xs text-obsidian/65 max-w-md leading-relaxed">
          {description}
        </p>
      )}
      {action && <div className="pt-2">{action}</div>}
    </div>
  )
}
