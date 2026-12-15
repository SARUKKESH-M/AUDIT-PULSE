import type { ReactNode } from 'react'

export interface CardHeaderProps {
  title: string
  subtitle?: string
  eyebrow?: string
  icon?: ReactNode
  action?: ReactNode
  className?: string
}

export default function CardHeader({
  title,
  subtitle,
  eyebrow,
  icon,
  action,
  className = '',
}: CardHeaderProps) {
  return (
    <div className={`flex items-start justify-between gap-3 mb-4 ${className}`}>
      <div className="flex items-start gap-2.5 min-w-0">
        {icon && (
          <div className="mt-0.5 text-accent shrink-0" aria-hidden="true">
            {icon}
          </div>
        )}
        <div className="min-w-0">
          {eyebrow && (
            <p className="text-[11px] font-semibold uppercase tracking-wider text-obsidian/55 mb-0.5">
              {eyebrow}
            </p>
          )}
          <h2 className="text-sm font-semibold text-obsidian uppercase tracking-wider">
            {title}
          </h2>
          {subtitle && (
            <p className="text-xs text-obsidian/65 mt-1 leading-relaxed">
              {subtitle}
            </p>
          )}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}
