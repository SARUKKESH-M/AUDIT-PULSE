import { Loader2 } from 'lucide-react'

export interface LoadingIndicatorProps {
  label?: string
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

const ICON_SIZES = {
  sm: 'w-4 h-4',
  md: 'w-5 h-5',
  lg: 'w-7 h-7',
}

export default function LoadingIndicator({
  label = 'Loading...',
  size = 'md',
  className = '',
}: LoadingIndicatorProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`inline-flex items-center justify-center gap-2.5 text-obsidian/75 ${className}`}
    >
      <Loader2 className={`${ICON_SIZES[size]} animate-spin text-accent`} />
      <span className="text-sm font-medium">{label}</span>
    </div>
  )
}
