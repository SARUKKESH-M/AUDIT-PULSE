import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Loader2 } from 'lucide-react'
import { FOCUS_RING, TRANSITIONS } from '../../styles/tokens'

export type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'dark'
  | 'success'
  | 'ghost'
  | 'outline'

export type ButtonSize = 'sm' | 'md' | 'lg'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
  leftIcon?: ReactNode
  rightIcon?: ReactNode
  fullWidth?: boolean
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: 'bg-accent text-surface hover:bg-accent/90 border border-accent',
  secondary:
    'bg-cream text-obsidian hover:bg-cream/85 border border-obsidian/15',
  dark: 'bg-obsidian text-surface hover:bg-obsidian/90 border border-obsidian',
  success:
    'bg-deepgreen text-surface hover:bg-deepgreen/90 border border-deepgreen',
  ghost:
    'bg-transparent text-obsidian/80 hover:bg-obsidian/5 hover:text-obsidian border border-transparent',
  outline:
    'bg-surface text-obsidian border border-obsidian/20 hover:border-accent hover:text-accent',
}

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: 'px-2.5 py-1.5 text-xs gap-1.5',
  md: 'px-3.5 py-2 text-xs sm:text-sm gap-2',
  lg: 'px-4 py-2.5 text-sm gap-2.5',
}

export default function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  leftIcon,
  rightIcon,
  fullWidth = false,
  disabled,
  type = 'button',
  className = '',
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center rounded-md font-semibold ${TRANSITIONS.base} ${FOCUS_RING} disabled:opacity-50 disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${
        fullWidth ? 'w-full' : ''
      } ${className}`}
      {...rest}
    >
      {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" /> : leftIcon}
      <span>{children}</span>
      {!loading && rightIcon}
    </button>
  )
}
