export const PALETTE = {
  obsidian: '#161616',
  greyBlack: '#161616',
  pearl: '#F2F1ED',
  neonPurple: '#8A2BE2',
  white: '#F4F6FC',
  deepGreen: '#0F3D3A',
  cream: '#F5DABE',
} as const

export const TYPOGRAPHY = {
  sans: "Inter, system-ui, -apple-system, sans-serif",
  display: "'Space Grotesk', Inter, system-ui, sans-serif",
  mono: "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace",
} as const

export const SPACING = {
  pageX: 'px-4 sm:px-6 lg:px-8',
  pageY: 'py-6 sm:py-8',
  cardPad: 'p-5 sm:p-6',
  sectionGap: 'space-y-6',
} as const

export const RADIUS = {
  control: 'rounded-md',
  card: 'rounded-lg',
  panel: 'rounded-xl',
  pill: 'rounded-full',
} as const

export const SHADOWS = {
  card: 'shadow-card',
  elevated: 'shadow-elevated',
} as const

export const BORDERS = {
  subtle: 'border border-obsidian/10',
  medium: 'border border-obsidian/20',
  darkPanel: 'border border-surface/10',
  accent: 'border border-accent',
} as const

export const FOCUS_RING =
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface'

export const TRANSITIONS = {
  base: 'transition-colors duration-150 ease-out',
  layout: 'transition-all duration-200 ease-out',
} as const

export const BREAKPOINTS = {
  sm: '640px',
  md: '768px',
  lg: '1024px',
  xl: '1280px',
} as const
