import { useState } from 'react';
import { format } from 'date-fns';
import {
  Download, ExternalLink, FileText, Search, TrendingUp,
} from 'lucide-react';

import { ConfidenceMeter } from '@/components/incidents/IncidentBadges';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { cn } from '@/lib/utils';

// ── Mock data ─────────────────────────────────────────────────────────────────

const MOCK_REPORTS = [
  {
    id: 'rca-001',
    investigationId: 'inv-001',
    incidentTitle: 'DB Connection Pool Exhaustion - Orders API',
    severity: 'HIGH' as const,
    rootCause: 'Database connection pool exhausted due to slow queries caused by missing index on orders.created_at column, compounded by 3.2× traffic spike.',
    confidence: 0.87,
    summary: 'The orders service experienced a cascading failure when a missing database index caused query execution times to spike from 0.3s to 12s. Combined with a traffic spike, this exhausted the connection pool of 20 connections within 2 minutes.',
    impact: 'Service degradation for 8 minutes. Estimated 2,400 failed transactions. $48,000 revenue impact. 3 downstream services affected.',
    recommendations: [
      'Add index on orders(created_at, status) — P0 — Due: Today',
      'Increase connection pool from 20 to 50 — P0 — Due: Today',
      'Implement circuit breaker with 5s timeout — P1 — Due: This week',
      'Add slow query monitoring alert (>1s threshold) — P1 — Due: This week',
      'Consider read replica for reporting queries — P2 — Due: Next sprint',
    ],
    generatedAt: new Date(Date.now() - 3600000).toISOString(),
  },
  {
    id: 'rca-002',
    investigationId: 'inv-002',
    incidentTitle: 'Memory Leak - Auth Service',
    severity: 'MEDIUM' as const,
    rootCause: 'JWT token cache growing unbounded due to missing TTL configuration in the Redis client initialization.',
    confidence: 0.76,
    summary: 'Auth service memory grew from 256MB to 2.1GB over 6 hours due to an unbounded JWT token cache.',
    impact: 'Auth service OOM restart. 90-second downtime. All users required to re-authenticate.',
    recommendations: [
      'Set Redis key TTL to match JWT expiry — P0',
      'Add memory limit monitoring alert — P1',
    ],
    generatedAt: new Date(Date.now() - 86400000).toISOString(),
  },
];

function ReportCard({
  report,
  selected,
  onClick,
}: {
  report: typeof MOCK_REPORTS[0];
  selected: boolean;
  onClick: () => void;
}) {
  const severityColor = {
    CRITICAL: 'border-red-500/30 text-red-400',
    HIGH:     'border-orange-500/30 text-orange-400',
    MEDIUM:   'border-amber-500/30 text-amber-400',
    LOW:      'border-blue-500/30 text-blue-400',
  }[report.severity];

  return (
    <button
      onClick={onClick}
      className={cn(
        'w-full text-left rounded-lg border p-3 transition-all hover:border-primary/40',
        selected ? 'border-primary/50 bg-primary/5' : 'border-border bg-card hover:bg-muted/30',
      )}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <p className="text-sm font-medium leading-snug line-clamp-2">{report.incidentTitle}</p>
        <span className={cn('text-[10px] font-semibold border rounded-full px-1.5 py-0.5 shrink-0', severityColor)}>
          {report.severity}
        </span>
      </div>
      <ConfidenceMeter value={report.confidence} />
      <p className="text-[10px] text-muted-foreground mt-2">
        {format(new Date(report.generatedAt), 'MMM d, yyyy HH:mm')}
      </p>
    </button>
  );
}

function ReportDetail({ report }: { report: typeof MOCK_REPORTS[0] }) {
  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <h3 className="text-base font-bold">{report.incidentTitle}</h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            Generated {format(new Date(report.generatedAt), 'MMM d, yyyy • HH:mm')} UTC
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" className="gap-1.5">
            <Download className="h-3.5 w-3.5" />
            PDF
          </Button>
          <Button variant="outline" size="sm" className="gap-1.5">
            <ExternalLink className="h-3.5 w-3.5" />
            Markdown
          </Button>
        </div>
      </div>

      <Tabs defaultValue="summary">
        <TabsList>
          <TabsTrigger value="summary">Executive Summary</TabsTrigger>
          <TabsTrigger value="rca">Root Cause</TabsTrigger>
          <TabsTrigger value="recs">Recommendations</TabsTrigger>
          <TabsTrigger value="impact">Impact</TabsTrigger>
        </TabsList>

        <TabsContent value="summary">
          <Card>
            <CardContent className="pt-4">
              <div className="space-y-4">
                <div>
                  <p className="text-xs text-muted-foreground uppercase tracking-wide mb-2">Overall Confidence</p>
                  <div className="flex items-center gap-3">
                    <ConfidenceMeter value={report.confidence} />
                    <span className="text-sm font-semibold">{Math.round(report.confidence * 100)}%</span>
                  </div>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground uppercase tracking-wide mb-2">Summary</p>
                  <p className="text-sm leading-relaxed">{report.summary}</p>
                </div>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="rca">
          <Card>
            <CardContent className="pt-4">
              <div className="rounded-lg border border-red-500/20 bg-red-500/5 p-4">
                <p className="text-xs text-red-400 uppercase tracking-wide font-semibold mb-2">Root Cause</p>
                <p className="text-sm leading-relaxed">{report.rootCause}</p>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="recs">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-emerald-400" />
                {report.recommendations.length} Recommendations
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-0">
              <ol className="space-y-3">
                {report.recommendations.map((rec, i) => {
                  const priority = rec.includes('P0') ? 'text-red-400' : rec.includes('P1') ? 'text-amber-400' : 'text-blue-400';
                  return (
                    <li key={i} className="flex items-start gap-3 text-sm">
                      <span className={cn('font-bold tabular-nums shrink-0 mt-0.5', priority)}>{i + 1}.</span>
                      <span>{rec}</span>
                    </li>
                  );
                })}
              </ol>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="impact">
          <Card>
            <CardContent className="pt-4">
              <div className="rounded-lg border border-orange-500/20 bg-orange-500/5 p-4">
                <p className="text-xs text-orange-400 uppercase tracking-wide font-semibold mb-2">Impact Assessment</p>
                <p className="text-sm leading-relaxed">{report.impact}</p>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

export function ReportsPage() {
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<typeof MOCK_REPORTS[0] | null>(MOCK_REPORTS[0]);

  const filtered = MOCK_REPORTS.filter(
    (r) => !search || r.incidentTitle.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold">RCA Reports</h2>
        <p className="text-sm text-muted-foreground mt-0.5">AI-generated root cause analysis reports</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[300px_1fr] h-[calc(100vh-200px)]">
        {/* Report list */}
        <div className="flex flex-col gap-3">
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input placeholder="Search reports..." value={search} onChange={(e) => setSearch(e.target.value)} className="pl-9 h-9" />
          </div>
          <ScrollArea className="flex-1">
            <div className="space-y-2 pr-1">
              {filtered.map((r) => (
                <ReportCard
                  key={r.id}
                  report={r}
                  selected={selected?.id === r.id}
                  onClick={() => setSelected(r)}
                />
              ))}
              {filtered.length === 0 && (
                <div className="text-center py-8 text-muted-foreground text-sm">
                  No reports found.
                </div>
              )}
            </div>
          </ScrollArea>
        </div>

        {/* Report detail */}
        <ScrollArea className="rounded-lg">
          {selected ? (
            <ReportDetail report={selected} />
          ) : (
            <Card className="flex flex-col items-center justify-center h-64 text-center">
              <FileText className="h-8 w-8 text-muted-foreground mb-3" />
              <p className="font-medium">Select a report</p>
              <p className="text-sm text-muted-foreground mt-1">Click a report on the left to view its details</p>
            </Card>
          )}
        </ScrollArea>
      </div>
    </div>
  );
}
