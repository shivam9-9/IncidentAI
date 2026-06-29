import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { formatDistanceToNow } from 'date-fns';
import {
  ChevronDown, ExternalLink, Filter, Plus, RefreshCw, Search, X,
} from 'lucide-react';

import { SeverityBadge, SeverityDot, StatusBadge } from '@/components/incidents/IncidentBadges';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { useIncidentsList } from '@/hooks/useIncidents';
import type { IncidentSeverity, IncidentStatus } from '@/types';
import { cn } from '@/lib/utils';

const SEVERITIES: IncidentSeverity[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];
const STATUSES: IncidentStatus[] = ['OPEN', 'INVESTIGATING', 'MITIGATED', 'RESOLVED', 'CLOSED'];

export function IncidentsPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [severity, setSeverity] = useState<IncidentSeverity | ''>('');
  const [status, setStatus] = useState<IncidentStatus | ''>('');
  const [page, setPage] = useState(0);

  const { data, isLoading, isFetching, refetch } = useIncidentsList({
    page,
    size: 15,
    severity: severity || undefined,
    status: status || undefined,
  });

  const filtered = data?.content.filter((i) =>
    !search || i.title.toLowerCase().includes(search.toLowerCase()),
  ) ?? [];

  const hasFilters = !!severity || !!status || !!search;

  function clearFilters() {
    setSearch('');
    setSeverity('');
    setStatus('');
    setPage(0);
  }

  return (
    <div className="space-y-4">

      {/* ── Toolbar ────────────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2 flex-1 min-w-0">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search incidents..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 h-9"
            />
          </div>

          {/* Severity filter */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" className={cn('h-9 gap-1.5', severity && 'border-primary text-primary')}>
                <Filter className="h-3.5 w-3.5" />
                {severity || 'Severity'}
                <ChevronDown className="h-3.5 w-3.5" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuLabel>Severity</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={() => setSeverity('')}>All</DropdownMenuItem>
              {SEVERITIES.map((s) => (
                <DropdownMenuItem key={s} onClick={() => { setSeverity(s); setPage(0); }}>
                  <SeverityDot severity={s} />
                  <span className="ml-2">{s}</span>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          {/* Status filter */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" className={cn('h-9 gap-1.5', status && 'border-primary text-primary')}>
                {status || 'Status'}
                <ChevronDown className="h-3.5 w-3.5" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuLabel>Status</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onClick={() => setStatus('')}>All</DropdownMenuItem>
              {STATUSES.map((s) => (
                <DropdownMenuItem key={s} onClick={() => { setStatus(s); setPage(0); }}>
                  {s}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          {hasFilters && (
            <Button variant="ghost" size="sm" onClick={clearFilters} className="h-9 gap-1.5 text-muted-foreground">
              <X className="h-3.5 w-3.5" />
              Clear
            </Button>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Button variant="ghost" size="icon" onClick={() => refetch()} disabled={isFetching} className="h-9 w-9">
            <RefreshCw className={cn('h-4 w-4', isFetching && 'animate-spin')} />
          </Button>
          <Button asChild>
            <Link to="/incidents/new">
              <Plus className="mr-2 h-4 w-4" />
              New Incident
            </Link>
          </Button>
        </div>
      </div>

      {/* ── Table card ─────────────────────────────────────────────────────── */}
      <Card>
        <CardHeader className="py-3 px-4 border-b border-border">
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span>
              {isLoading ? '...' : `${data?.totalElements ?? filtered.length} incident${data?.totalElements !== 1 ? 's' : ''}`}
              {hasFilters && ' (filtered)'}
            </span>
            {data && (
              <span>
                Page {data.page + 1} of {data.totalPages}
              </span>
            )}
          </div>
        </CardHeader>

        {/* Header row */}
        <div className="hidden md:grid grid-cols-[1fr_120px_140px_160px_120px] gap-4 px-4 py-2 text-xs font-medium text-muted-foreground uppercase tracking-wide border-b border-border">
          <span>Title</span>
          <span>Severity</span>
          <span>Status</span>
          <span>Created</span>
          <span className="text-right">Actions</span>
        </div>

        <CardContent className="p-0">
          {isLoading ? (
            <div className="divide-y divide-border">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="grid grid-cols-[1fr_120px_140px_160px_120px] gap-4 px-4 py-3 items-center">
                  <Skeleton className="h-4 w-3/4" />
                  <Skeleton className="h-5 w-20 rounded-full" />
                  <Skeleton className="h-5 w-24 rounded-full" />
                  <Skeleton className="h-4 w-28" />
                  <Skeleton className="h-8 w-20 ml-auto rounded" />
                </div>
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-center gap-3">
              <div className="rounded-full bg-muted p-4">
                <Search className="h-6 w-6 text-muted-foreground" />
              </div>
              <div>
                <p className="font-medium">No incidents found</p>
                <p className="text-sm text-muted-foreground mt-1">
                  {hasFilters
                    ? 'Try adjusting your filters.'
                    : 'Create your first incident to get started.'}
                </p>
              </div>
              {!hasFilters && (
                <Button asChild size="sm">
                  <Link to="/incidents/new">
                    <Plus className="mr-2 h-4 w-4" />
                    Report Incident
                  </Link>
                </Button>
              )}
            </div>
          ) : (
            <div className="divide-y divide-border">
              {filtered.map((inc) => (
                <div
                  key={inc.id}
                  onClick={() => navigate(`/incidents/${inc.id}`)}
                  className="group grid grid-cols-[1fr] md:grid-cols-[1fr_120px_140px_160px_120px] gap-2 md:gap-4 px-4 py-3 items-start md:items-center cursor-pointer hover:bg-muted/30 transition-colors"
                >
                  <div className="flex items-start gap-2.5">
                    <span
                      className="mt-1.5 h-2 w-2 rounded-full shrink-0"
                      style={{ background: { CRITICAL: '#ef4444', HIGH: '#f97316', MEDIUM: '#f59e0b', LOW: '#3b82f6' }[inc.severity] }}
                    />
                    <div className="min-w-0">
                      <p className="text-sm font-medium line-clamp-1 group-hover:text-primary transition-colors">
                        {inc.title}
                      </p>
                      {inc.description && (
                        <p className="text-xs text-muted-foreground line-clamp-1 mt-0.5 hidden sm:block">
                          {inc.description}
                        </p>
                      )}
                      {/* Mobile badges */}
                      <div className="flex flex-wrap gap-1.5 mt-1 md:hidden">
                        <SeverityBadge severity={inc.severity} />
                        <StatusBadge status={inc.status} />
                      </div>
                    </div>
                  </div>
                  <div className="hidden md:block"><SeverityBadge severity={inc.severity} /></div>
                  <div className="hidden md:block"><StatusBadge status={inc.status} /></div>
                  <div className="hidden md:flex flex-col gap-0.5 text-xs text-muted-foreground">
                    <span>{formatDistanceToNow(new Date(inc.createdAt), { addSuffix: true })}</span>
                  </div>
                  <div className="hidden md:flex justify-end">
                    <Button
                      variant="ghost"
                      size="sm"
                      asChild
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Link to={`/incidents/${inc.id}`} className="gap-1.5">
                        <ExternalLink className="h-3.5 w-3.5" />
                        View
                      </Link>
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>

        {/* Pagination */}
        {data && data.totalPages > 1 && (
          <div className="flex items-center justify-center gap-2 border-t border-border px-4 py-3">
            <Button variant="outline" size="sm" onClick={() => setPage((p) => p - 1)} disabled={page === 0}>
              Previous
            </Button>
            <span className="text-sm text-muted-foreground">
              {page + 1} / {data.totalPages}
            </span>
            <Button variant="outline" size="sm" onClick={() => setPage((p) => p + 1)} disabled={page >= data.totalPages - 1}>
              Next
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}
