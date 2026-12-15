import { LogOut, Menu, Play, RefreshCw, User } from 'lucide-react'
import type { AuthUser, Dashboard } from '../../types'
import { Badge, Button } from '../ui'

interface TopbarProps {
  sectionTitle: string
  dashboard: Dashboard | null
  currentUser: AuthUser | null
  refreshLoading: boolean
  onOpenMobileMenu: () => void
  onQuickRunAudit: () => void
  onRefresh: () => void
  onLogout: () => void
}

function gradeBadgeVariant(
  grade: string
): 'success' | 'accent' | 'cream' | 'obsidian' {
  if (grade === 'A') return 'success'
  if (grade === 'B') return 'accent'
  if (grade === 'C') return 'cream'
  return 'obsidian'
}

export default function Topbar({
  sectionTitle,
  dashboard,
  currentUser,
  refreshLoading,
  onOpenMobileMenu,
  onQuickRunAudit,
  onRefresh,
  onLogout,
}: TopbarProps) {
  return (
    <header className="sticky top-0 z-30 bg-surface/95 backdrop-blur border-b border-obsidian/10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 min-h-16 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="lg:hidden p-2 rounded-md border border-obsidian/15 bg-pearl text-obsidian hover:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <Menu className="w-4 h-4" />
          </button>

          <div className="min-w-0">
            <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-obsidian/55">
              <span>AuditPulse</span>
              <span>/</span>
              <span className="text-accent font-semibold">{sectionTitle}</span>
            </div>
            <h1 className="font-display text-lg sm:text-xl font-bold text-obsidian leading-tight truncate">
              {sectionTitle}
            </h1>
          </div>

          {dashboard && (
            <Badge
              variant={gradeBadgeVariant(dashboard.trust_score.grade)}
              className="hidden md:inline-flex font-mono"
            >
              Trust {dashboard.trust_score.score.toFixed(1)} ·{' '}
              {dashboard.trust_score.grade}
            </Badge>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:gap-2.5">
          {currentUser && (
            <span
              className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-obsidian/15 bg-pearl text-obsidian text-xs font-medium max-w-[210px]"
              title={currentUser.email}
            >
              <User className="w-3.5 h-3.5 text-accent shrink-0" />
              <span className="truncate">{currentUser.email}</span>
            </span>
          )}

          <Button
            variant="primary"
            size="sm"
            onClick={onQuickRunAudit}
            leftIcon={<Play className="w-3.5 h-3.5" />}
          >
            <span className="hidden sm:inline">Quick Run Audit</span>
            <span className="sm:hidden">Run</span>
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={onRefresh}
            disabled={refreshLoading}
            title="Refresh compliance posture and active workspace view"
            aria-label="Refresh posture and active view"
            leftIcon={
              <RefreshCw
                className={`w-3.5 h-3.5 ${refreshLoading ? 'animate-spin' : ''}`}
              />
            }
          >
            Refresh
          </Button>

          <Button
            variant="ghost"
            size="sm"
            onClick={onLogout}
            aria-label="Log out"
            leftIcon={<LogOut className="w-3.5 h-3.5" />}
            className="border border-obsidian/15 bg-pearl/70 hover:bg-obsidian hover:text-surface"
          >
            Log out
          </Button>
        </div>
      </div>
    </header>
  )
}
