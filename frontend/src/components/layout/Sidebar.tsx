import { useRef } from 'react'
import { ChevronLeft, ChevronRight, ShieldCheck, X } from 'lucide-react'
import { useDialogFocusTrap } from '../ui/useDialogFocusTrap'
import { NAV_ITEMS, type NavItem, type NavSectionKey } from './navigation'

interface SidebarProps {
  activeSection: NavSectionKey
  onSelectSection: (section: NavSectionKey) => void
  collapsed: boolean
  onToggleCollapse: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
}

function NavList({
  items,
  activeSection,
  collapsed,
  onSelect,
}: {
  items: NavItem[]
  activeSection: NavSectionKey
  collapsed: boolean
  onSelect: (section: NavSectionKey) => void
}) {
  return (
    <ul className="space-y-1">
      {items.map((item) => {
        const Icon = item.icon
        const isActive = activeSection === item.key
        return (
          <li key={item.key}>
            <button
              type="button"
              onClick={() => onSelect(item.key)}
              title={collapsed ? item.label : undefined}
              aria-current={isActive ? 'page' : undefined}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                isActive
                  ? 'bg-accent/20 text-surface border-l-2 border-accent'
                  : 'text-surface/75 hover:text-surface hover:bg-surface/8 border-l-2 border-transparent'
              } ${collapsed ? 'justify-center px-2' : ''}`}
            >
              <Icon
                className={`w-4 h-4 shrink-0 ${
                  isActive ? 'text-accent' : 'text-surface/65'
                }`}
              />
              {!collapsed && (
                <span className="truncate flex-1 text-left">{item.label}</span>
              )}
              {!collapsed && !item.implementedInUi02 && (
                <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded-sm bg-surface/10 text-cream/85">
                  Soon
                </span>
              )}
            </button>
          </li>
        )
      })}
    </ul>
  )
}

export default function Sidebar({
  activeSection,
  onSelectSection,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const mobileDrawerRef = useRef<HTMLElement | null>(null)
  useDialogFocusTrap(mobileOpen, mobileDrawerRef, onCloseMobile)

  const workspaceItems = NAV_ITEMS.filter((i) => i.group === 'WORKSPACE')
  const accountItems = NAV_ITEMS.filter((i) => i.group === 'ACCOUNT')

  const renderSidebarContent = (isMobile: boolean) => {
    const isCollapsed = !isMobile && collapsed
    return (
      <div className="h-full flex flex-col bg-obsidian text-surface select-none">
        <div
          className={`h-16 px-4 border-b border-surface/10 flex items-center ${
            isCollapsed ? 'justify-center' : 'justify-between'
          } gap-2 shrink-0`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-md bg-accent/20 border border-accent/50 flex items-center justify-center shrink-0">
              <ShieldCheck className="w-4 h-4 text-accent" />
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <p className="font-display text-sm font-bold text-surface tracking-tight truncate">
                  AuditPulse
                </p>
                <p className="text-[11px] text-cream/80 truncate">
                  Continuous GRC
                </p>
              </div>
            )}
          </div>

          {isMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="p-1.5 rounded-md text-surface/75 hover:text-surface hover:bg-surface/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <X className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden lg:inline-flex p-1.5 rounded-md text-surface/65 hover:text-surface hover:bg-surface/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              {collapsed ? (
                <ChevronRight className="w-4 h-4" />
              ) : (
                <ChevronLeft className="w-4 h-4" />
              )}
            </button>
          )}
        </div>

        <nav
          aria-label="Primary"
          className="flex-1 overflow-y-auto px-3 py-4 space-y-6"
        >
          <div>
            {!isCollapsed && (
              <p className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-widest text-surface/45">
                Workspace
              </p>
            )}
            <NavList
              items={workspaceItems}
              activeSection={activeSection}
              collapsed={isCollapsed}
              onSelect={(sec) => {
                onSelectSection(sec)
                if (isMobile) onCloseMobile()
              }}
            />
          </div>

          <div className="pt-2 border-t border-surface/10">
            {!isCollapsed && (
              <p className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-widest text-surface/45">
                Account
              </p>
            )}
            <NavList
              items={accountItems}
              activeSection={activeSection}
              collapsed={isCollapsed}
              onSelect={(sec) => {
                onSelectSection(sec)
                if (isMobile) onCloseMobile()
              }}
            />
          </div>
        </nav>

        {!isCollapsed && (
          <div className="p-4 border-t border-surface/10 text-[11px] text-surface/60">
            <div className="flex items-center gap-2 text-cream">
              <span className="w-2 h-2 rounded-full bg-deepgreen ring-2 ring-cream/30" />
              <span className="font-medium">Google Session Active</span>
            </div>
            <p className="mt-1 text-surface/50">
              Tamper-evident audit workspace
            </p>
          </div>
        )}
      </div>
    )
  }

  return (
    <>
      <aside
        className={`hidden lg:block shrink-0 border-r border-obsidian/20 transition-all duration-200 ${
          collapsed ? 'w-[76px]' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderSidebarContent(false)}</div>
      </aside>

      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden flex"
          role="dialog"
          aria-modal="true"
          aria-label="Workspace navigation"
        >
          <div
            className="fixed inset-0 bg-obsidian/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside
            ref={mobileDrawerRef}
            tabIndex={-1}
            className="relative z-10 w-72 max-w-[85vw] h-full shadow-elevated focus:outline-none"
          >
            {renderSidebarContent(true)}
          </aside>
        </div>
      )}
    </>
  )
}
