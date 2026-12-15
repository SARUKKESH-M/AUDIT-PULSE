import { useId, type InputHTMLAttributes, type ReactNode } from 'react'
import { FOCUS_RING, TRANSITIONS } from '../../styles/tokens'

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  helperText?: string
  error?: string
  leftIcon?: ReactNode
}

export default function Input({
  label,
  helperText,
  error,
  leftIcon,
  id,
  className = '',
  ...rest
}: InputProps) {
  const autoId = useId()
  const inputId = id ?? autoId

  return (
    <div className="space-y-1.5">
      {label && (
        <label
          htmlFor={inputId}
          className="block text-xs font-semibold uppercase tracking-wider text-obsidian/80"
        >
          {label}
        </label>
      )}
      <div className="relative">
        {leftIcon && (
          <div
            className="absolute left-3 top-1/2 -translate-y-1/2 text-obsidian/50 pointer-events-none"
            aria-hidden="true"
          >
            {leftIcon}
          </div>
        )}
        <input
          id={inputId}
          aria-invalid={Boolean(error) || undefined}
          className={`w-full rounded-md border bg-pearl text-obsidian text-sm placeholder:text-obsidian/40 ${
            leftIcon ? 'pl-9 pr-3' : 'px-3'
          } py-2 ${TRANSITIONS.base} ${FOCUS_RING} ${
            error
              ? 'border-obsidian ring-1 ring-obsidian/20'
              : 'border-obsidian/20 hover:border-obsidian/35 focus:border-accent'
          } ${className}`}
          {...rest}
        />
      </div>
      {error ? (
        <p className="text-xs font-medium text-obsidian">{error}</p>
      ) : (
        helperText && <p className="text-xs text-obsidian/60">{helperText}</p>
      )}
    </div>
  )
}
