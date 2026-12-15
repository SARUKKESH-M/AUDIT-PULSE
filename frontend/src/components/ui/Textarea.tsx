import { useId, type TextareaHTMLAttributes } from 'react'
import { FOCUS_RING, TRANSITIONS } from '../../styles/tokens'

export interface TextareaProps
  extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string
  helperText?: string
  error?: string
}

export default function Textarea({
  label,
  helperText,
  error,
  id,
  className = '',
  ...rest
}: TextareaProps) {
  const autoId = useId()
  const textareaId = id ?? autoId

  return (
    <div className="space-y-1.5">
      {label && (
        <label
          htmlFor={textareaId}
          className="block text-xs font-semibold uppercase tracking-wider text-obsidian/80"
        >
          {label}
        </label>
      )}
      <textarea
        id={textareaId}
        aria-invalid={Boolean(error) || undefined}
        className={`w-full rounded-md border bg-pearl text-obsidian text-sm placeholder:text-obsidian/40 px-3 py-2 ${TRANSITIONS.base} ${FOCUS_RING} ${
          error
            ? 'border-obsidian'
            : 'border-obsidian/20 hover:border-obsidian/35 focus:border-accent'
        } ${className}`}
        {...rest}
      />
      {error ? (
        <p className="text-xs font-medium text-obsidian">{error}</p>
      ) : (
        helperText && <p className="text-xs text-obsidian/60">{helperText}</p>
      )}
    </div>
  )
}
