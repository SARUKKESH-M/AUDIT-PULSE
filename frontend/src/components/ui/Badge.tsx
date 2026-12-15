import type { HTMLAttributes, ReactNode } from 'react'

export type BadgeVariant =
  | 'neutral'
  | 'accent'
  | 'success'
  | 'cream'
  | 'obsidian'
  | 'outline'

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant
  children: ReactNode
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  neutral: 'bg-obsidian/8 text-obsidian border border-obsidian/10',
  accent: 'bg-accent/15 text-obsidian border border-accent/40',
  success: 'bg-deepgreen/12 text-deepgreen border border-deepgreen/25',
  cream: 'bg-cream text-obsidian border border-obsidian/15',
  obsidian: 'bg-obsidian text-surface border border-obsidian',
  outline: 'bg-transparent text-obsidian/80 border border-obsidian/20',
}

export default function Badge({
  variant = 'neutral',
  className = '',
  children,
  ...rest
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-sm text-xs font-semibold ${BADGE_CLASSES[variant]} ${className}`}
      {...rest}
    >
      {children}
    </span>
  )
}
