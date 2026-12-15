import { useId, type SelectHTMLAttributes } from 'react'
import { ChevronDown } from 'lucide-react'
import { FOCUS_RING, TRANSITIONS } from '../../styles/tokens'

export interface SelectOption {
  value: string
  label: string
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string
  helperText?: string
  error?: string
  options?: SelectOption[]
}

export default function Select({
  label,
  helperText,
  error,
  options,
  children,
  id,
  className = '',
  ...rest
}: SelectProps) {
  const autoId = useId()
  const selectId = id ?? autoId

  return (
    <div className="space-y-1.5">
      {label && (
        <label
          htmlFor={selectId}
          className="block text-xs font-semibold uppercase tracking-wider text-obsidian/80"
        >
          {label}
        </label>
      )}
      <div className="relative">
        <select
          id={selectId}
          aria-invalid={Boolean(error) || undefined}
          className={`w-full appearance-none rounded-md border bg-pearl text-obsidian text-sm pl-3 pr-9 py-2 ${TRANSITIONS.base} ${FOCUS_RING} ${
            error
              ? 'border-obsidian'
              : 'border-obsidian/20 hover:border-obsidian/35 focus:border-accent'
          } ${className}`}
          {...rest}
        >
          {options
            ? options.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))
            : children}
        </select>
        <ChevronDown
          className="w-4 h-4 text-obsidian/55 absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none"
          aria-hidden="true"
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
