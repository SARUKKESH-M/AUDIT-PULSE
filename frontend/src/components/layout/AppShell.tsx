import { useState, type ReactNode } from 'react'
import type { AuthUser, Dashboard } from '../../types'
import { NAV_ITEMS, type NavSectionKey } from './navigation'
import Sidebar from './Sidebar'
import Topbar from './Topbar'

interface AppShellProps {
  activeSection: NavSectionKey
  onSelectSection: (section: NavSectionKey) => void
  dashboard: Dashboard | null
  currentUser: AuthUser | null
  refreshLoading: boolean
  onQuickRunAudit: () => void
  onRefresh: () => void
  onLogout: () => void
  children: ReactNode
}

export default function AppShell({
  activeSection,
  onSelectSection,
  dashboard,
  currentUser,
  refreshLoading,
  onQuickRunAudit,
  onRefresh,
  onLogout,
  children,
}: AppShellProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const currentNav =
    NAV_ITEMS.find((item) => item.key === activeSection) ?? NAV_ITEMS[0]

  return (
    <div className="min-h-screen bg-pearl text-obsidian flex">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={onSelectSection}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        <Topbar
          sectionTitle={currentNav.label}
          dashboard={dashboard}
          currentUser={currentUser}
          refreshLoading={refreshLoading}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onQuickRunAudit={onQuickRunAudit}
          onRefresh={onRefresh}
          onLogout={onLogout}
        />

        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8 space-y-6">
          {children}
        </main>
      </div>
    </div>
  )
}
