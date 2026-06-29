import {
  Activity, AlertTriangle, ArrowRight, BarChart3,
  CheckCircle2, Clock, Flame, Plus, Search, TrendingDown, TrendingUp,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import {
  Area, AreaChart, CartesianGrid, Cell,
  Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

import { StatusBadge } from '@/components/incidents/IncidentBadges';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { useIncidentsList, useIncidentStats } from '@/hooks/useIncidents';
import { cn } from '@/lib/utils';
import type { IncidentSeverity } from '@/types';
import { formatDistanceToNow } from 'date-fns';

// ── Mock trend data ───────────────────────────────────────────────────────────

const TREND_DATA = Array.from({ length: 14 }, (_, i) => ({
  date: `Jun ${i + 15}`,
  incidents: Math.floor(Math.random() * 8) + 1,
  resolved: Math.floor(Math.random() * 6) + 1,
}));

const MTTR_DATA = Array.from({ length: 7 }, (_, i) => ({
  day: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][i],
  hours: +(Math.random() * 3 + 0.5).toFixed(1),
}));

const SEVERITY_COLORS: Record<IncidentSeverity, string> = {
  CRITICAL: '#ef4444',
  HIGH:     '#f97316',
  MEDIUM:   '#f59e0b',
  LOW:      '#3b82f6',
};

// ── KPI card ──────────────────────────────────────────────────────────────────

function KpiCard({
  label, value, delta, deltaLabel, icon: Icon, accent, loading, href,
}: {
  label: string;
  value: number | string;
  delta?: number;
  deltaLabel?: string;
  icon: React.ElementType;
  accent: string;
  loading?: boolean;
  href?: string;
}) {
  const isPositive = delta !== undefined && delta >= 0;
  const DeltaIcon = isPositive ? TrendingUp : TrendingDown;

  return (
    <Card className={cn('relative overflow-hidden transition-all hover:shadow-md', href && 'cursor-pointer')}>
      <CardContent className="pt-5 pb-4">
        {loading ? (
          <div className="space-y-2">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-9 w-16" />
            <Skeleton className="h-3 w-32" />
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">{label}</span>
              <div className={cn('rounded-full p-1.5', accent.replace('text-', 'bg-').replace('400', '400/15').replace('500', '500/15'))}>
                <Icon className={cn('h-3.5 w-3.5', accent)} />
              </div>
            </div>
            <p className={cn('text-3xl font-bold tabular-nums', accent)}>{value}</p>
            {delta !== undefined && (
              <div className={cn('flex items-center gap-1 mt-1.5 text-xs', isPositive ? 'text-emerald-500' : 'text-red-500')}>
                <DeltaIcon className="h-3 w-3" />
                <span>{Math.abs(delta)}% {deltaLabel ?? 'vs last week'}</span>
              </div>
            )}
          </>
        )}
      </CardContent>
      {/* Accent stripe */}
      <div className={cn('absolute top-0 left-0 h-0.5 w-full', accent.replace('text-', 'bg-'))} />
    </Card>
  );
}

// ── Custom tooltip for charts ─────────────────────────────────────────────────

function ChartTooltip({ active, payload, label }: Record<string, unknown>) {
  if (!active || !payload) return null;
  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2 shadow-md text-xs">
      <p className="font-medium text-foreground mb-1">{label as string}</p>
      {(payload as { name: string; value: number; color: string }[]).map((p) => (
        <p key={p.name} style={{ color: p.color }}>
          {p.name}: <strong>{p.value}</strong>
        </p>
      ))}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export function DashboardPage() {
  const { data: stats, isLoading: statsLoading } = useIncidentStats();
  const { data: recent, isLoading: recentLoading } = useIncidentsList({ page: 0, size: 6 });

  // Severity distribution
  const sevCounts = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 };
  if (recent) {
    for (const inc of recent.content) {
      if (inc.severity in sevCounts) sevCounts[inc.severity as IncidentSeverity]++;
    }
  }
  const pieData = Object.entries(sevCounts)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => ({ name: k, value: v, color: SEVERITY_COLORS[k as IncidentSeverity] }));

  return (
    <div className="space-y-6">

      {/* ── Header row ────────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold tracking-tight">Good evening 👋</h2>
          <p className="text-muted-foreground text-sm mt-0.5">Here's what's happening with your systems.</p>
        </div>
        <Button asChild>
          <Link to="/incidents/new">
            <Plus className="mr-2 h-4 w-4" />
            New Incident
          </Link>
        </Button>
      </div>

      {/* ── KPI cards ─────────────────────────────────────────────────────── */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Open Incidents"   value={stats?.open ?? 0}     delta={-12} icon={AlertTriangle}  accent="text-red-500"     loading={statsLoading} />
        <KpiCard label="Investigating"    value={stats?.investigating ?? 0} delta={5} icon={Clock}       accent="text-amber-500"   loading={statsLoading} />
        <KpiCard label="Critical Active"  value={stats?.critical ?? 0}  delta={-8}  icon={Flame}         accent="text-orange-500"  loading={statsLoading} />
        <KpiCard label="Resolved"         value={stats?.resolved ?? 0}  delta={18}  icon={CheckCircle2}  accent="text-emerald-500" loading={statsLoading} />
      </div>

      {/* ── Charts row ────────────────────────────────────────────────────── */}
      <div className="grid gap-4 lg:grid-cols-3">

        {/* Trend chart */}
        <Card className="lg:col-span-2">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Incident Trend</CardTitle>
            <CardDescription>New vs resolved — last 14 days</CardDescription>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart data={TREND_DATA}>
                <defs>
                  <linearGradient id="gInc" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="gRes" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: 'hsl(var(--muted-foreground))' }} axisLine={false} tickLine={false} interval={3} />
                <YAxis tick={{ fontSize: 10, fill: 'hsl(var(--muted-foreground))' }} axisLine={false} tickLine={false} width={24} />
                <Tooltip content={<ChartTooltip />} />
                <Area type="monotone" dataKey="incidents" name="New"      stroke="#ef4444" strokeWidth={2} fill="url(#gInc)" dot={false} />
                <Area type="monotone" dataKey="resolved"  name="Resolved" stroke="#10b981" strokeWidth={2} fill="url(#gRes)" dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        {/* Severity pie */}
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">By Severity</CardTitle>
            <CardDescription>Current open incidents</CardDescription>
          </CardHeader>
          <CardContent>
            {recentLoading ? (
              <div className="flex items-center justify-center h-[200px]">
                <Skeleton className="h-32 w-32 rounded-full" />
              </div>
            ) : pieData.length === 0 ? (
              <div className="flex h-[200px] items-center justify-center text-muted-foreground text-sm">
                No data yet
              </div>
            ) : (
              <>
                <ResponsiveContainer width="100%" height={160}>
                  <PieChart>
                    <Pie data={pieData} cx="50%" cy="50%" innerRadius={45} outerRadius={70} paddingAngle={3} dataKey="value">
                      {pieData.map((entry, i) => (
                        <Cell key={i} fill={entry.color} stroke="transparent" />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{ background: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: 8, fontSize: 12 }}
                    />
                  </PieChart>
                </ResponsiveContainer>
                <div className="space-y-1.5 mt-2">
                  {pieData.map((d) => (
                    <div key={d.name} className="flex items-center justify-between text-xs">
                      <div className="flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-full" style={{ background: d.color }} />
                        <span className="text-muted-foreground capitalize">{d.name.toLowerCase()}</span>
                      </div>
                      <span className="font-semibold tabular-nums">{d.value}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* ── Bottom row ────────────────────────────────────────────────────── */}
      <div className="grid gap-4 lg:grid-cols-5">

        {/* Recent incidents */}
        <Card className="lg:col-span-3">
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <div>
                <CardTitle className="text-base">Recent Incidents</CardTitle>
                <CardDescription>Latest across all severities</CardDescription>
              </div>
              <Button variant="ghost" size="sm" asChild>
                <Link to="/incidents" className="gap-1">
                  View all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </div>
          </CardHeader>
          <CardContent className="pt-0">
            {recentLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="flex items-center gap-3 py-1.5">
                    <Skeleton className="h-2.5 w-2.5 rounded-full" />
                    <Skeleton className="h-4 flex-1" />
                    <Skeleton className="h-5 w-16 rounded-full" />
                  </div>
                ))}
              </div>
            ) : !recent?.content.length ? (
              <div className="py-10 text-center text-muted-foreground text-sm">
                No incidents yet.{' '}
                <Link to="/incidents/new" className="text-primary hover:underline">Create one.</Link>
              </div>
            ) : (
              <div className="space-y-0 divide-y divide-border">
                {recent.content.map((inc) => (
                  <div key={inc.id} className="flex items-center gap-3 py-2.5">
                    <span
                      className="h-2.5 w-2.5 rounded-full shrink-0"
                      style={{ background: SEVERITY_COLORS[inc.severity] }}
                    />
                    <div className="flex-1 min-w-0">
                      <Link
                        to={`/incidents/${inc.id}`}
                        className="text-sm font-medium hover:text-primary transition-colors line-clamp-1"
                      >
                        {inc.title}
                      </Link>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        {formatDistanceToNow(new Date(inc.createdAt), { addSuffix: true })}
                      </p>
                    </div>
                    <StatusBadge status={inc.status} />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Quick actions + MTTR */}
        <div className="lg:col-span-2 space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">Quick Actions</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 pt-0">
              {[
                { label: 'Report Incident',    icon: AlertTriangle, to: '/incidents/new',    variant: 'default' as const },
                { label: 'Start Investigation', icon: Search,        to: '/investigations',   variant: 'outline' as const },
                { label: 'View Reports',       icon: BarChart3,     to: '/reports',          variant: 'outline' as const },
                { label: 'Audit Logs',         icon: Activity,      to: '/audit-logs',       variant: 'outline' as const },
              ].map(({ label, icon: Icon, to, variant }) => (
                <Button key={to} variant={variant} className="w-full justify-start gap-2" size="sm" asChild>
                  <Link to={to}>
                    <Icon className="h-4 w-4" />
                    {label}
                  </Link>
                </Button>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">MTTR</CardTitle>
              <CardDescription>Mean time to resolve (hrs)</CardDescription>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={100}>
                <AreaChart data={MTTR_DATA} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
                  <defs>
                    <linearGradient id="gMttr" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="day" tick={{ fontSize: 10, fill: 'hsl(var(--muted-foreground))' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 10, fill: 'hsl(var(--muted-foreground))' }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{ background: 'hsl(var(--card))', border: '1px solid hsl(var(--border))', borderRadius: 8, fontSize: 11 }}
                    formatter={(v: number) => [`${v}h`, 'MTTR']}
                  />
                  <Area type="monotone" dataKey="hours" stroke="#6366f1" strokeWidth={2} fill="url(#gMttr)" dot={false} />
                </AreaChart>
              </ResponsiveContainer>
              <div className="flex items-baseline gap-1 mt-2">
                <span className="text-2xl font-bold text-indigo-400">1.8h</span>
                <span className="text-xs text-emerald-500 flex items-center gap-0.5">
                  <TrendingDown className="h-3 w-3" /> -14%
                </span>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
