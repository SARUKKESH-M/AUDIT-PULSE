import { useRef, type ReactNode } from 'react'
import { X } from 'lucide-react'
import { FOCUS_RING } from '../../styles/tokens'
import { useDialogFocusTrap } from './useDialogFocusTrap'

export interface SlideOverDrawerProps {
  open: boolean
  onClose: () => void
  title: string
  subtitle?: string
  children: ReactNode
}

export default function SlideOverDrawer({
  open,
  onClose,
  title,
  subtitle,
  children,
}: SlideOverDrawerProps) {
  const panelRef = useRef<HTMLElement | null>(null)
  useDialogFocusTrap(open, panelRef, onClose)

  if (!open) {
    return null
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        className="fixed inset-0 bg-obsidian/55 backdrop-blur-[1px]"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        ref={panelRef}
        tabIndex={-1}
        className="relative z-10 w-full max-w-md bg-surface text-obsidian h-full shadow-elevated border-l border-obsidian/15 flex flex-col focus:outline-none"
      >
        <div className="px-6 py-4 border-b border-obsidian/10 flex items-start justify-between gap-4 bg-pearl/70">
          <div>
            <h2 className="text-base font-bold text-obsidian font-display">
              {title}
            </h2>
            {subtitle && (
              <p className="text-xs text-obsidian/65 mt-0.5">{subtitle}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close panel"
            className={`p-1.5 rounded-md text-obsidian/70 hover:text-obsidian hover:bg-obsidian/10 ${FOCUS_RING}`}
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-6">{children}</div>
      </aside>
    </div>
  )
}
