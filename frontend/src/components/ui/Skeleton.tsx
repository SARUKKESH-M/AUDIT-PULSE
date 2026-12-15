export interface SkeletonProps {
  variant?: 'rect' | 'text' | 'circle'
  className?: string
}

export default function Skeleton({
  variant = 'rect',
  className = '',
}: SkeletonProps) {
  const shape =
    variant === 'circle'
      ? 'rounded-full'
      : variant === 'text'
      ? 'rounded-sm h-4'
      : 'rounded-md'

  return (
    <div
      aria-hidden="true"
      className={`animate-pulse bg-obsidian/10 ${shape} ${className}`}
    />
  )
}
