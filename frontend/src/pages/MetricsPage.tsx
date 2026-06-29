import { useMemo, useState } from 'react';
import { format as dateFmt, subHours } from 'date-fns';
import {
  AlertCircle, BarChart2,
  Cpu, Database, Gauge, RefreshCw, Sparkles, TrendingDown, TrendingUp, Zap,
} from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select } from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import {
  CartesianGrid, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';

import {
  METRIC_TYPES,
  useAllTimeSeries,
  useDistinctMetricServices,
  useMetricSummary,
  useSeedMetrics,
} from '@/hooks/useMetrics';
import type { MetricSummary, MetricTimePoint, MetricType } from '@/types';

// ── constants ─────────────────────────────────────────────────────────────────

type IconComponent = React.ComponentType<{ className?: string; style?: React.CSSProperties }>;

const METRIC_CONFIG: Record<
  MetricType,
  { label: string; unit: string; color: string; icon: IconComponent; higherIsBad: boolean; decimals: number }
> = {
  CPU_USAGE:     { label: 'CPU Usage',     unit: '%',     color: '#3b82f6', icon: Cpu,         higherIsBad: true,  decimals: 1 },
  MEMORY_USAGE:  { label: 'Memory Usage',  unit: '%',     color: '#a855f7', icon: Database,    higherIsBad: true,  decimals: 1 },
  RESPONSE_TIME: { label: 'Response Time', unit: 'ms',    color: '#f97316', icon: Gauge,       higherIsBad: true,  decimals: 0 },
  ERROR_RATE:    { label: 'Error Rate',    unit: '%',     color: '#ef4444', icon: AlertCircle, higherIsBad: true,  decimals: 2 },
  THROUGHPUT:    { label: 'Throughput',    unit: 'req/s', color: '#22c55e', icon: Zap,         higherIsBad: false, decimals: 0 },
};

interface TimeRange { label: string; hours: number }
const TIME_RANGES: TimeRange[] = [
  { label: '1h',  hours: 1  },
  { label: '6h',  hours: 6  },
  { label: '24h', hours: 24 },
  { label: '7d',  hours: 168 },
  { label: '30d', hours: 720 },
];

const SEED_HOURS: { label: string; hours: number }[] = [
  { label: '24 hours',  hours: 24  },
  { label: '7 days',    hours: 168 },
  { label: '30 days',   hours: 720 },
];

// ── helpers ───────────────────────────────────────────────────────────────────

function fmtValue(value: number, type: MetricType): string {
  const { unit, decimals } = METRIC_CONFIG[type] ?? { unit: '', decimals: 2 };
  return `${value.toFixed(decimals)}${unit}`;
}

function fmtChartTs(ts: string, hoursRange: number): string {
  try {
    const d = new Date(ts);
    return hoursRange <= 6 ? dateFmt(d, 'HH:mm') : dateFmt(d, 'MM/dd HH:mm');
  } catch { return ts; }
}

function trendColor(trend: number | null, higherIsBad: boolean): string {
  if (trend === null || Math.abs(trend) < 5) return 'text-muted-foreground';
  const isUp = trend > 0;
  return isUp === higherIsBad ? 'text-red-400' : 'text-green-400';
}

// ── sub-components ────────────────────────────────────────────────────────────

function SummaryCard({ summary, type }: { summary: MetricSummary | undefined; type: MetricType }) {
  const cfg = METRIC_CONFIG[type];
  const Icon = cfg.icon;
  const isLoading = !summary;

  return (
    <Card className="overflow-hidden">
      <CardHeader className="pb-2 pt-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <div className="rounded-md p-1.5" style={{ backgroundColor: `${cfg.color}22` }}>
              <Icon className="h-4 w-4" style={{ color: cfg.color }} />
            </div>
            <span className="text-sm font-medium text-muted-foreground">{cfg.label}</span>
          </div>
          {summary?.trendPercent !== null && summary?.trendPercent !== undefined && (
            <Badge
              className={`gap-0.5 text-[10px] ${trendColor(summary.trendPercent, cfg.higherIsBad)} border-0 bg-transparent`}
            >
              {summary.trendPercent > 0
                ? <TrendingUp className="h-3 w-3" />
                : <TrendingDown className="h-3 w-3" />
              }
              {Math.abs(summary.trendPercent).toFixed(1)}%
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="pb-4">
        {isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-8 w-24" />
            <Skeleton className="h-3 w-full" />
          </div>
        ) : (
          <>
            <p className="text-3xl font-bold tracking-tight" style={{ color: cfg.color }}>
              {fmtValue(summary.current, type)}
            </p>
            <div className="mt-2 grid grid-cols-3 gap-1 text-[11px] text-muted-foreground">
              <div><span className="block font-medium">Min</span>{fmtValue(summary.min, type)}</div>
              <div><span className="block font-medium">Avg</span>{fmtValue(summary.avg, type)}</div>
              <div><span className="block font-medium">Max</span>{fmtValue(summary.max, type)}</div>
            </div>
            <p className="mt-1.5 text-[10px] text-muted-foreground">
              {summary.dataPoints.toLocaleString()} data points
            </p>
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ── chart ─────────────────────────────────────────────────────────────────────

interface MetricChartProps {
  type: MetricType;
  points: MetricTimePoint[];
  isLoading: boolean;
  hoursRange: number;
  avg?: number;
}

function MetricChart({ type, points, isLoading, hoursRange, avg }: MetricChartProps) {
  const cfg = METRIC_CONFIG[type];

  const chartData = useMemo(
    () => points.map((p) => ({ ts: p.timestamp, value: p.value, label: fmtChartTs(p.timestamp, hoursRange) })),
    [points, hoursRange],
  );

  const yAxisTickFormatter = (v: number) => `${v.toFixed(cfg.decimals)}${cfg.unit}`;
  const tooltipFormatter   = (v: number) => [`${v.toFixed(cfg.decimals)}${cfg.unit}`, cfg.label];

  return (
    <Card>
      <CardHeader className="pb-1 pt-4">
        <div className="flex items-center gap-2">
          <div className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: cfg.color }} />
          <CardTitle className="text-sm font-medium">{cfg.label}</CardTitle>
          {isLoading && <RefreshCw className="h-3 w-3 animate-spin text-muted-foreground" />}
        </div>
      </CardHeader>
      <CardContent className="pb-4">
        {isLoading ? (
          <div className="flex h-[180px] items-center justify-center">
            <Skeleton className="h-full w-full" />
          </div>
        ) : points.length === 0 ? (
          <div className="flex h-[180px] items-center justify-center text-xs text-muted-foreground">
            No data for this period
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={180}>
            <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" strokeOpacity={0.5} />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 10, fill: 'hsl(var(--muted-foreground))' }}
                tickLine={false}
                axisLine={false}
                interval="preserveStartEnd"
              />
              <YAxis
                tick={{ fontSize: 10, fill: 'hsl(var(--muted-foreground))' }}
                tickLine={false}
                axisLine={false}
                tickFormatter={yAxisTickFormatter}
                width={56}
              />
              <Tooltip
                formatter={tooltipFormatter}
                labelFormatter={(l) => `Time: ${l}`}
                contentStyle={{
                  backgroundColor: 'hsl(var(--card))',
                  border:          '1px solid hsl(var(--border))',
                  borderRadius:    '8px',
                  fontSize:        12,
                }}
              />
              {avg !== undefined && (
                <ReferenceLine
                  y={avg}
                  stroke={cfg.color}
                  strokeDasharray="4 4"
                  strokeOpacity={0.5}
                  label={{ value: 'avg', position: 'right', fontSize: 9, fill: cfg.color }}
                />
              )}
              <Line
                type="monotone"
                dataKey="value"
                stroke={cfg.color}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 3 }}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  );
}

// ── seed panel ────────────────────────────────────────────────────────────────

function SeedPanel({ onClose }: { onClose: () => void }) {
  const [seedService,  setSeedService]  = useState('demo-service');
  const [seedHours,    setSeedHours]    = useState(24);
  const [seedInterval, setSeedInterval] = useState(1);
  const seed = useSeedMetrics();

  const handleSeed = async () => {
    if (!seedService.trim()) return;
    await seed.mutateAsync({ serviceName: seedService.trim(), hoursBack: seedHours, intervalMinutes: seedInterval });
  };

  return (
    <Card className="border-primary/30 bg-primary/5">
      <CardHeader className="pb-2 pt-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            <CardTitle className="text-sm">Generate Sample Data</CardTitle>
          </div>
          <Button variant="ghost" size="sm" className="h-6 text-xs" onClick={onClose}>✕</Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Creates synthetic CPU, Memory, Response Time, Error Rate, and Throughput data for a service.
        </p>
      </CardHeader>
      <CardContent className="space-y-3 pb-4">
        <div className="grid grid-cols-3 gap-3">
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Service Name</label>
            <Input
              className="h-8 text-xs"
              value={seedService}
              placeholder="e.g. payment-service"
              onChange={(e) => setSeedService(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Time Range</label>
            <Select
              className="h-8 text-xs"
              value={String(seedHours)}
              onChange={(e) => setSeedHours(Number(e.target.value))}
            >
              {SEED_HOURS.map(({ label, hours }) => (
                <option key={hours} value={hours}>{label}</option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Interval</label>
            <Select
              className="h-8 text-xs"
              value={String(seedInterval)}
              onChange={(e) => setSeedInterval(Number(e.target.value))}
            >
              <option value={1}>Every 1 min</option>
              <option value={5}>Every 5 min</option>
              <option value={15}>Every 15 min</option>
            </Select>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Button
            size="sm"
            className="gap-2"
            disabled={!seedService.trim() || seed.isPending}
            onClick={handleSeed}
          >
            {seed.isPending && <RefreshCw className="h-3.5 w-3.5 animate-spin" />}
            {seed.isPending ? 'Generating…' : 'Generate Data'}
          </Button>
          {seed.isSuccess && seed.data && (
            <p className="text-xs text-green-400">
              ✓ Ingested {seed.data.totalPointsIngested.toLocaleString()} points for{' '}
              <strong>{seed.data.serviceName}</strong>
            </p>
          )}
          {seed.isError && (
            <p className="text-xs text-red-400">{seed.error?.message}</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

// ── main page ─────────────────────────────────────────────────────────────────

export function MetricsPage() {
  const [selectedService, setSelectedService] = useState('');
  const [timeRange,       setTimeRange]       = useState<TimeRange>(TIME_RANGES[2]); // 24h
  const [showSeed,        setShowSeed]        = useState(false);

  // Compute ISO strings for the selected window
  const now      = useMemo(() => new Date(), []);
  const endStr   = useMemo(() => now.toISOString(), [now]);
  const startStr = useMemo(
    () => subHours(now, timeRange.hours).toISOString(),
    [now, timeRange],
  );

  const { data: services = [], isLoading: loadingServices } = useDistinctMetricServices();

  const { data: summaries = [], isLoading: loadingSummary, refetch: refetchSummary } = useMetricSummary(
    { serviceName: selectedService || undefined, start: startStr, end: endStr },
  );

  const timeSeriesResults = useAllTimeSeries(selectedService, startStr, endStr);

  const isFetching = loadingSummary || timeSeriesResults.some((r) => r.isFetching);

  // Build summary lookup: type → MetricSummary
  const summaryByType = useMemo(() => {
    const map: Partial<Record<string, MetricSummary>> = {};
    summaries.forEach((s) => { map[s.metricType] = s; });
    return map;
  }, [summaries]);

  // Refresh everything
  const handleRefresh = () => {
    refetchSummary();
    timeSeriesResults.forEach((r) => r.refetch());
  };

  const hasService = !!selectedService;

  return (
    <div className="flex flex-col gap-6">

      {/* ── seed panel ── */}
      {showSeed && <SeedPanel onClose={() => setShowSeed(false)} />}

      {/* ── header ── */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Metrics Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Service performance metrics and trend analysis
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" className="gap-1.5" onClick={handleRefresh}>
            <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
          <Button
            size="sm"
            variant={showSeed ? 'secondary' : 'outline'}
            className="gap-1.5"
            onClick={() => setShowSeed((v) => !v)}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Sample Data
          </Button>
        </div>
      </div>

      {/* ── filter bar ── */}
      <div className="flex flex-wrap items-end gap-3">
        {/* service selector */}
        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-muted-foreground">Service</label>
          {loadingServices ? (
            <Skeleton className="h-9 w-[200px]" />
          ) : (
            <Select
              className="h-9 w-[200px]"
              value={selectedService}
              onChange={(e) => setSelectedService(e.target.value)}
            >
              <option value="">Select a service…</option>
              {services.map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          )}
        </div>

        {/* time range buttons */}
        <div className="flex flex-col gap-1">
          <label className="text-xs font-medium text-muted-foreground">Time Range</label>
          <div className="flex rounded-md border border-border">
            {TIME_RANGES.map((tr) => (
              <button
                key={tr.label}
                onClick={() => setTimeRange(tr)}
                className={`px-3 py-1.5 text-xs font-medium transition-colors first:rounded-l-md last:rounded-r-md
                  ${timeRange.label === tr.label
                    ? 'bg-primary text-primary-foreground'
                    : 'hover:bg-muted text-muted-foreground'}`}
              >
                {tr.label}
              </button>
            ))}
          </div>
        </div>

        {/* active window label */}
        {hasService && (
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-muted-foreground">Window</label>
            <p className="text-xs text-muted-foreground">
              {dateFmt(subHours(now, timeRange.hours), 'MMM d, HH:mm')} →{' '}
              {dateFmt(now, 'MMM d, HH:mm')}
            </p>
          </div>
        )}
      </div>

      {/* ── no service selected ── */}
      {!hasService && (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center gap-3 py-16">
            <BarChart2 className="h-12 w-12 text-muted-foreground opacity-30" />
            <p className="font-medium text-muted-foreground">Select a service to view metrics</p>
            <p className="text-sm text-muted-foreground">
              {services.length === 0
                ? 'No services found. Generate sample data to get started.'
                : `${services.length} service${services.length !== 1 ? 's' : ''} available`}
            </p>
            <Button variant="outline" size="sm" className="gap-2" onClick={() => setShowSeed(true)}>
              <Sparkles className="h-3.5 w-3.5" />
              Generate Sample Data
            </Button>
          </CardContent>
        </Card>
      )}

      {/* ── summary cards ── */}
      {hasService && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {METRIC_TYPES.map((type) => (
            <SummaryCard
              key={type}
              type={type}
              summary={summaryByType[type]}
            />
          ))}
        </div>
      )}

      {/* ── charts grid ── */}
      {hasService && (
        <>
          {/* top row: CPU + Memory */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {(['CPU_USAGE', 'MEMORY_USAGE'] as MetricType[]).map((type) => {
              const result = timeSeriesResults[METRIC_TYPES.indexOf(type)];
              return (
                <MetricChart
                  key={type}
                  type={type}
                  points={result?.data?.points ?? []}
                  isLoading={result?.isLoading ?? false}
                  hoursRange={timeRange.hours}
                  avg={summaryByType[type]?.avg}
                />
              );
            })}
          </div>

          {/* middle: Response Time (full width) */}
          {(() => {
            const result = timeSeriesResults[METRIC_TYPES.indexOf('RESPONSE_TIME')];
            return (
              <MetricChart
                type="RESPONSE_TIME"
                points={result?.data?.points ?? []}
                isLoading={result?.isLoading ?? false}
                hoursRange={timeRange.hours}
                avg={summaryByType['RESPONSE_TIME']?.avg}
              />
            );
          })()}

          {/* bottom row: Error Rate + Throughput */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {(['ERROR_RATE', 'THROUGHPUT'] as MetricType[]).map((type) => {
              const result = timeSeriesResults[METRIC_TYPES.indexOf(type)];
              return (
                <MetricChart
                  key={type}
                  type={type}
                  points={result?.data?.points ?? []}
                  isLoading={result?.isLoading ?? false}
                  hoursRange={timeRange.hours}
                  avg={summaryByType[type]?.avg}
                />
              );
            })}
          </div>
        </>
      )}

      {/* ── error state ── */}
      {hasService && timeSeriesResults.some((r) => r.isError) && (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertTitle>Failed to load metrics</AlertTitle>
          <AlertDescription>
            {timeSeriesResults.find((r) => r.isError)?.error?.message ?? 'Unknown error'}
          </AlertDescription>
        </Alert>
      )}

      {/* ── legend ── */}
      {hasService && (
        <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
          <span className="font-medium">Metrics:</span>
          {METRIC_TYPES.map((type) => {
            const cfg = METRIC_CONFIG[type];
            return (
              <div key={type} className="flex items-center gap-1">
                <div className="h-2 w-2 rounded-full" style={{ backgroundColor: cfg.color }} />
                <span>{cfg.label} ({cfg.unit})</span>
              </div>
            );
          })}
          <span className="ml-2 opacity-60">— — avg reference line</span>
        </div>
      )}
    </div>
  );
}
