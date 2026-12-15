import type { HTMLAttributes, ReactNode } from 'react'

export type CardTone = 'surface' | 'pearl' | 'obsidian' | 'cream'

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  tone?: CardTone
  padding?: 'none' | 'sm' | 'md' | 'lg'
  children: ReactNode
}

const TONE_CLASSES: Record<CardTone, string> = {
  surface: 'bg-surface text-obsidian border border-obsidian/10 shadow-card',
  pearl: 'bg-pearl text-obsidian border border-obsidian/12',
  obsidian: 'bg-obsidian text-surface border border-surface/10 shadow-elevated',
  cream: 'bg-cream/65 text-obsidian border border-obsidian/15',
}

const PADDING_CLASSES: Record<'none' | 'sm' | 'md' | 'lg', string> = {
  none: '',
  sm: 'p-4',
  md: 'p-5 sm:p-6',
  lg: 'p-6 sm:p-8',
}

export default function Card({
  tone = 'surface',
  padding = 'md',
  className = '',
  children,
  ...rest
}: CardProps) {
  return (
    <section
      className={`rounded-lg ${TONE_CLASSES[tone]} ${PADDING_CLASSES[padding]} ${className}`}
      {...rest}
    >
      {children}
    </section>
  )
}
