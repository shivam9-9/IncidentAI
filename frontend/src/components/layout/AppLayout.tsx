import { Outlet, useLocation } from 'react-router-dom';
import { ThemeProvider } from '@/components/theme-provider';
import { Header } from '@/components/layout/Header';
import { Sidebar } from '@/components/layout/Sidebar';

const PAGE_META: Record<string, { title: string; description: string }> = {
  '/':               { title: 'Dashboard',         description: 'Overview of incidents and investigations' },
  '/incidents':      { title: 'Incidents',          description: 'Manage production incidents' },
  '/incidents/new':  { title: 'New Incident',       description: 'Report a new production incident' },
  '/logs':           { title: 'Log Explorer',       description: 'Search and explore application logs' },
  '/metrics':        { title: 'Metrics',            description: 'Monitor service metrics and trends' },
  '/investigations': { title: 'Investigations',     description: 'AI-powered root cause analysis' },
  '/reports':        { title: 'RCA Reports',        description: 'Root cause analysis reports' },
  '/settings':       { title: 'Settings',           description: 'Configure integrations and preferences' },
  '/audit-logs':     { title: 'Audit Logs',         description: 'Immutable activity audit trail' },
};

function getMeta(pathname: string) {
  if (PAGE_META[pathname]) return PAGE_META[pathname];
  if (pathname.startsWith('/incidents/')) return { title: 'Incident Detail', description: 'View and manage this incident' };
  if (pathname.startsWith('/investigations/')) return { title: 'Investigation', description: 'Agent investigation details' };
  return { title: 'IncidentAI', description: '' };
}

export function AppLayout() {
  const { pathname } = useLocation();
  const meta = getMeta(pathname);

  return (
    <ThemeProvider>
      <div className="flex h-screen w-full overflow-hidden bg-background">
        <Sidebar />
        <div className="flex flex-1 min-w-0 flex-col overflow-hidden">
          <Header title={meta.title} description={meta.description} />
          <main className="flex-1 overflow-auto">
            <div className="container mx-auto max-w-7xl p-4 md:p-6">
              <Outlet />
            </div>
          </main>
        </div>
      </div>
    </ThemeProvider>
  );
}
