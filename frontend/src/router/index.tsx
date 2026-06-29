import { createBrowserRouter } from 'react-router-dom';

import { AppLayout }          from '@/components/layout/AppLayout';
import { AuditLogsPage }      from '@/pages/AuditLogsPage';
import { CreateIncidentPage } from '@/pages/CreateIncidentPage';
import { DashboardPage }      from '@/pages/DashboardPage';
import { IncidentDetailPage } from '@/pages/IncidentDetailPage';
import { IncidentsPage }      from '@/pages/IncidentsPage';
import { InvestigationsPage } from '@/pages/InvestigationsPage';
import { LogsPage }           from '@/pages/LogsPage';
import { MetricsPage }        from '@/pages/MetricsPage';
import { ReportsPage }        from '@/pages/ReportsPage';
import { SettingsPage }       from '@/pages/SettingsPage';

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true,            element: <DashboardPage /> },
      { path: 'incidents',      element: <IncidentsPage /> },
      { path: 'incidents/new',  element: <CreateIncidentPage /> },
      { path: 'incidents/:id',  element: <IncidentDetailPage /> },
      { path: 'logs',           element: <LogsPage /> },
      { path: 'metrics',        element: <MetricsPage /> },
      { path: 'investigations', element: <InvestigationsPage /> },
      { path: 'reports',        element: <ReportsPage /> },
      { path: 'settings',       element: <SettingsPage /> },
      { path: 'audit-logs',     element: <AuditLogsPage /> },
    ],
  },
]);
