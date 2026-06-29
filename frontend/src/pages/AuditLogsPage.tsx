import { useState } from 'react';
import { format } from 'date-fns';
import { ChevronDown, Filter, RefreshCw, Search, Shield, X } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { useAuditLogs } from '@/hooks/useInvestigations';
import { cn } from '@/lib/utils';
import type { AuditLog } from '@/types';

const OUTCOME_CONFIG = {
  SUCCESS: { className: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' },
  FAILURE: { className: 'bg-red-500/10 text-red-400 border-red-500/20' },
  DENIED:  { className: 'bg-orange-500/10 text-orange-400 border-orange-500/20' },
};

function OutcomeBadge({ outcome }: { outcome: AuditLog['outcome'] }) {
  const cfg = OUTCOME_CONFIG[outcome] ?? OUTCOME_CONFIG.SUCCESS;
  return (
    <span className={cn('inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold', cfg.className)}>
      {outcome}
    </span>
  );
}

// ── Mock fallback ─────────────────────────────────────────────────────────────

const MOCK_LOGS: AuditLog[] = Array.from({ length: 12 }, (_, i) => ({
  id: `audit-${i}`,
  userEmail: ['alice@company.com', 'bob@company.com', 'carol@company.com'][i % 3],
  action: ['INCIDENT_CREATED', 'INVESTIGATION_STARTED', 'RCA_APPROVED', 'ROLE_GRANTED', 'SETTING_CHANGED'][i % 5],
  resourceType: ['INCIDENT', 'INVESTIGATION', 'REPORT', 'USER', 'SETTING'][i % 5],
  resourceId: `res-${1000 + i}`,
  outcome: (['SUCCESS', 'SUCCESS', 'SUCCESS', 'FAILURE', 'DENIED'] as const)[i % 5],
  ipAddress: '10.0.0.1',
  requestPath: ['/api/v1/incidents', '/api/v2/investigations/execute', '/api/v1/reports', '/api/v1/users/roles'][i % 4],
  durationMs: Math.floor(Math.random() * 500) + 10,
  createdAt: new Date(Date.now() - i * 3600000).toISOString(),
}));

const ACTIONS = ['INCIDENT_CREATED', 'INVESTIGATION_STARTED', 'RCA_APPROVED', 'ROLE_GRANTED', 'SETTING_CHANGED', 'LOGIN'];

export function AuditLogsPage() {
  const [search, setSearch] = useState('');
  const [actionFilter, setActionFilter] = useState('');
  const [page, setPage] = useState(0);

  const { data, isLoading, isFetching, refetch } = useAuditLogs({
    page,
    size: 20,
    action: actionFilter || undefined,
  });

  const logs = (data?.content ?? MOCK_LOGS).filter(
    (l) => !search ||
      l.action.toLowerCase().includes(search.toLowerCase()) ||
      (l.userEmail ?? '').toLowerCase().includes(search.toLowerCase()) ||
      (l.resourceId ?? '').toLowerCase().includes(search.toLowerCase()),
  );

  const hasFilters = !!search || !!actionFilter;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2">
            <Shield className="h-5 w-5 text-violet-400" />
            Audit Logs
          </h2>
          <p className="text-sm text-muted-foreground mt-0.5">Immutable record of all system actions</p>
        </div>
        <Button variant="ghost" size="icon" onClick={() => refetch()} disabled={isFetching} className="h-9 w-9">
          <RefreshCw className={cn('h-4 w-4', isFetching && 'animate-spin')} />
        </Button>
      </div>

      {/* Toolbar */}
      <div className="flex items-center gap-2 flex-wrap">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            placeholder="Search by action, email, resource..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9 h-9"
          />
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm" className={cn('h-9 gap-1.5', actionFilter && 'border-primary text-primary')}>
              <Filter className="h-3.5 w-3.5" />
              {actionFilter || 'Action'}
              <ChevronDown className="h-3.5 w-3.5" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuLabel>Filter by Action</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={() => setActionFilter('')}>All actions</DropdownMenuItem>
            {ACTIONS.map((a) => (
              <DropdownMenuItem key={a} onClick={() => { setActionFilter(a); setPage(0); }}>
                {a.replace(/_/g, ' ')}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        {hasFilters && (
          <Button variant="ghost" size="sm" onClick={() => { setSearch(''); setActionFilter(''); }} className="h-9 gap-1.5 text-muted-foreground">
            <X className="h-3.5 w-3.5" />
            Clear
          </Button>
        )}
      </div>

      {/* Table */}
      <Card>
        <CardHeader className="py-3 px-4 border-b border-border">
          <div className="hidden md:grid grid-cols-[180px_200px_160px_120px_100px_80px] gap-3 text-xs font-medium text-muted-foreground uppercase tracking-wide">
            <span>Timestamp</span>
            <span>Action</span>
            <span>User</span>
            <span>Resource</span>
            <span>Outcome</span>
            <span className="text-right">Duration</span>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="divide-y divide-border">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="flex gap-3 px-4 py-3 items-center">
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="h-4 flex-1" />
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="h-5 w-20 rounded-full ml-auto" />
                </div>
              ))}
            </div>
          ) : logs.length === 0 ? (
            <div className="text-center py-12 text-muted-foreground text-sm">
              No audit logs found.
            </div>
          ) : (
            <div className="divide-y divide-border">
              {logs.map((log) => (
                <div
                  key={log.id}
                  className="grid grid-cols-1 md:grid-cols-[180px_200px_160px_120px_100px_80px] gap-1 md:gap-3 px-4 py-3 hover:bg-muted/20 transition-colors"
                >
                  <div className="text-xs text-muted-foreground tabular-nums">
                    {format(new Date(log.createdAt), 'MMM d, HH:mm:ss')}
                  </div>
                  <div>
                    <p className="text-xs font-mono font-medium text-foreground">
                      {log.action}
                    </p>
                    {log.requestPath && (
                      <p className="text-[10px] text-muted-foreground truncate">{log.requestPath}</p>
                    )}
                  </div>
                  <div className="text-xs text-muted-foreground truncate">
                    {log.userEmail ?? log.userId ?? '—'}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {log.resourceType && (
                      <p className="font-medium text-foreground/80">{log.resourceType}</p>
                    )}
                    {log.resourceId && (
                      <p className="truncate text-[10px]">{log.resourceId}</p>
                    )}
                  </div>
                  <div><OutcomeBadge outcome={log.outcome} /></div>
                  <div className="text-xs text-muted-foreground text-right tabular-nums">
                    {log.durationMs !== undefined ? `${log.durationMs}ms` : '—'}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>

        {data && data.totalPages > 1 && (
          <div className="flex items-center justify-center gap-2 border-t border-border px-4 py-3">
            <Button variant="outline" size="sm" onClick={() => setPage((p) => p - 1)} disabled={page === 0}>Previous</Button>
            <span className="text-sm text-muted-foreground">{page + 1} / {data.totalPages}</span>
            <Button variant="outline" size="sm" onClick={() => setPage((p) => p + 1)} disabled={page >= data.totalPages - 1}>Next</Button>
          </div>
        )}
      </Card>
    </div>
  );
}
