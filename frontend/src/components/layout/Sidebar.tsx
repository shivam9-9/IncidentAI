import { NavLink } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  ChevronLeft,
  ClipboardList,
  FileText,
  LayoutDashboard,
  ScrollText,
  Search,
  Settings,
} from 'lucide-react';

import { cn } from '@/lib/utils';
import { useUiStore } from '@/stores';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';

const NAV_SECTIONS = [
  {
    label: 'Overview',
    items: [
      { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
    ],
  },
  {
    label: 'Operations',
    items: [
      { to: '/incidents', label: 'Incidents', icon: AlertTriangle },
      { to: '/investigations', label: 'Investigations', icon: Search },
      { to: '/reports', label: 'RCA Reports', icon: FileText },
    ],
  },
  {
    label: 'Observability',
    items: [
      { to: '/logs', label: 'Log Explorer', icon: ScrollText },
      { to: '/metrics', label: 'Metrics', icon: BarChart3 },
    ],
  },
  {
    label: 'Governance',
    items: [
      { to: '/audit-logs', label: 'Audit Logs', icon: ClipboardList },
    ],
  },
  {
    label: 'Config',
    items: [
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];

function NavItem({
  to,
  label,
  icon: Icon,
  end = false,
  collapsed,
}: {
  to: string;
  label: string;
  icon: React.ElementType;
  end?: boolean;
  collapsed: boolean;
}) {
  const content = (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        cn(
          'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-all duration-150',
          'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
          isActive
            ? 'bg-sidebar-primary/15 text-sidebar-primary border border-sidebar-primary/20'
            : 'text-sidebar-foreground/70',
          collapsed && 'justify-center px-2',
        )
      }
    >
      <Icon className={cn('shrink-0', collapsed ? 'h-5 w-5' : 'h-4 w-4')} />
      {!collapsed && <span className="truncate">{label}</span>}
    </NavLink>
  );

  if (collapsed) {
    return (
      <Tooltip>
        <TooltipTrigger asChild>{content}</TooltipTrigger>
        <TooltipContent side="right">{label}</TooltipContent>
      </Tooltip>
    );
  }
  return content;
}

export function Sidebar() {
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);

  return (
    <TooltipProvider delayDuration={0}>
      <aside
        className={cn(
          'relative flex h-full flex-col border-r border-sidebar-border bg-sidebar',
          'transition-all duration-300 ease-in-out',
          collapsed ? 'w-[60px]' : 'w-60',
        )}
      >
        {/* Logo */}
        <div
          className={cn(
            'flex h-16 shrink-0 items-center border-b border-sidebar-border px-4',
            collapsed ? 'justify-center' : 'gap-3',
          )}
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-primary/20 text-sidebar-primary">
            <Activity className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <p className="text-sm font-bold text-sidebar-accent-foreground truncate">IncidentAI</p>
              <p className="text-[10px] text-sidebar-muted truncate">SRE Intelligence</p>
            </div>
          )}
        </div>

        {/* Nav */}
        <nav className="flex-1 overflow-y-auto py-3 px-2">
          <div className="space-y-5">
            {NAV_SECTIONS.map((section) => (
              <div key={section.label}>
                {!collapsed && (
                  <p className="mb-1 px-3 text-[10px] font-semibold uppercase tracking-widest text-sidebar-muted">
                    {section.label}
                  </p>
                )}
                <div className="space-y-0.5">
                  {section.items.map((item) => (
                    <NavItem key={item.to} {...item} collapsed={collapsed} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </nav>

        {/* Collapse toggle */}
        <div className="border-t border-sidebar-border p-2">
          <button
            onClick={toggleSidebar}
            className={cn(
              'flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-sidebar-foreground/60',
              'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground transition-colors',
              collapsed && 'justify-center px-2',
            )}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            <ChevronLeft
              className={cn(
                'h-4 w-4 shrink-0 transition-transform duration-300',
                collapsed && 'rotate-180',
              )}
            />
            {!collapsed && <span>Collapse</span>}
          </button>
        </div>
      </aside>
    </TooltipProvider>
  );
}
