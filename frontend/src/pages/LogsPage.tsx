import { useCallback, useRef, useState } from 'react';
import { format as dateFmt } from 'date-fns';
import { AlertCircle, ChevronDown, ChevronRight, Filter, RefreshCw, Upload, X } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Select } from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { useDistinctLogServices, useLogsList, useUploadLogs } from '@/hooks/useLogs';
import type { LogEntry, LogFormat, LogLevel } from '@/types';
import type { LogSearchParams, LogUploadResult } from '@/api/logs';

// ── constants ─────────────────────────────────────────────────────────────────

const LOG_LEVELS: LogLevel[] = ['FATAL', 'ERROR', 'WARN', 'INFO', 'DEBUG', 'TRACE'];

const LOG_FORMATS: { value: LogFormat; label: string }[] = [
  { value: 'AUTO', label: 'Auto-detect' },
  { value: 'JSON', label: 'JSON' },
  { value: 'SPRING_BOOT', label: 'Spring Boot' },
  { value: 'NGINX', label: 'Nginx' },
  { value: 'PLAIN', label: 'Plain text' },
];

const LEVEL_BADGE_CLASS: Record<LogLevel, string> = {
  FATAL: 'bg-red-900 text-red-100 border-red-700',
  ERROR: 'bg-red-500/15 text-red-400 border-red-500/40',
  WARN:  'bg-yellow-500/15 text-yellow-400 border-yellow-500/40',
  INFO:  'bg-green-500/15 text-green-400 border-green-500/40',
  DEBUG: 'bg-blue-500/15 text-blue-400 border-blue-500/40',
  TRACE: 'bg-gray-500/15 text-gray-400 border-gray-500/40',
};

const LEVEL_ROW_BG: Record<LogLevel, string> = {
  FATAL: 'bg-red-950/40 hover:bg-red-950/60',
  ERROR: 'bg-red-900/10 hover:bg-red-900/20',
  WARN:  'bg-yellow-900/10 hover:bg-yellow-900/20',
  INFO:  'hover:bg-muted/50',
  DEBUG: 'hover:bg-muted/50',
  TRACE: 'opacity-70 hover:bg-muted/50',
};

// ── helpers ───────────────────────────────────────────────────────────────────

function LevelBadge({ level }: { level: LogLevel }) {
  return (
    <span
      className={`inline-block min-w-[52px] rounded border px-1.5 py-0.5 text-center font-mono text-xs font-semibold ${LEVEL_BADGE_CLASS[level]}`}
    >
      {level}
    </span>
  );
}

function fmtTs(ts: string): string {
  try { return dateFmt(new Date(ts), 'HH:mm:ss.SSS'); }
  catch { return ts; }
}

function fmtTsFull(ts: string): string {
  try { return dateFmt(new Date(ts), 'yyyy-MM-dd HH:mm:ss.SSS'); }
  catch { return ts; }
}

// ── upload panel ──────────────────────────────────────────────────────────────

function UploadPanel({ onClose }: { onClose: () => void }) {
  const [file, setFile]         = useState<File | null>(null);
  const [service, setService]   = useState('');
  const [logFmt, setLogFmt]     = useState<LogFormat>('AUTO');
  const [dragging, setDragging] = useState(false);
  const [result, setResult]     = useState<LogUploadResult | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const upload  = useUploadLogs();

  const handleFile = (f: File) => { setFile(f); setResult(null); };

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const f = e.dataTransfer.files[0];
    if (f) handleFile(f);
  }, []);

  const handleSubmit = async () => {
    if (!file || !service.trim()) return;
    try {
      const res = await upload.mutateAsync({ file, serviceName: service.trim(), format: logFmt });
      setResult(res);
    } catch { /* surfaced via upload.error */ }
  };

  return (
    <Card className="mb-2 border-border bg-card">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-semibold">Upload Log File</CardTitle>
        <Button variant="ghost" size="icon" className="h-6 w-6" onClick={onClose}>
          <X className="h-4 w-4" />
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* drop zone */}
        <div
          className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed p-8 transition-colors ${dragging ? 'border-primary bg-primary/5' : 'border-border hover:border-primary/60'}`}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileRef.current?.click()}
        >
          <Upload className="h-8 w-8 text-muted-foreground" />
          {file ? (
            <p className="text-sm font-medium text-foreground">
              {file.name}{' '}
              <span className="text-muted-foreground">({(file.size / 1024).toFixed(1)} KB)</span>
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">
              Drag &amp; drop a log file, or click to browse
            </p>
          )}
          <p className="text-xs text-muted-foreground">
            JSON · Spring Boot · Nginx · plain text · max 50 MB
          </p>
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            accept=".log,.txt,.json"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Service Name *</label>
            <Input
              placeholder="e.g. payment-service"
              value={service}
              onChange={(e) => setService(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Format</label>
            <Select
              value={logFmt}
              onChange={(e) => setLogFmt(e.target.value as LogFormat)}
            >
              {LOG_FORMATS.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </Select>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            onClick={handleSubmit}
            disabled={!file || !service.trim() || upload.isPending}
            className="gap-2"
          >
            {upload.isPending && <RefreshCw className="h-4 w-4 animate-spin" />}
            {upload.isPending ? 'Uploading…' : 'Upload & Parse'}
          </Button>
          {file && (
            <Button variant="ghost" size="sm" onClick={() => { setFile(null); setResult(null); if (fileRef.current) fileRef.current.value = ''; }}>
              Clear
            </Button>
          )}
        </div>

        {upload.isError && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Upload failed</AlertTitle>
            <AlertDescription>{upload.error?.message}</AlertDescription>
          </Alert>
        )}

        {result && (
          <div className={`rounded-lg border p-4 text-sm ${result.failedCount > 0 ? 'border-yellow-500/50 bg-yellow-500/5' : 'border-green-500/50 bg-green-500/5'}`}>
            <p className={`font-semibold ${result.failedCount > 0 ? 'text-yellow-400' : 'text-green-400'}`}>
              {result.parsedCount === result.totalLines
                ? `✓ All ${result.totalLines} lines parsed`
                : `Parsed ${result.parsedCount} / ${result.totalLines} lines`}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Service: <strong>{result.serviceName}</strong> · Format detected: <strong>{result.detectedFormat}</strong>
            </p>
            {result.failedCount > 0 && (
              <p className="mt-1 text-xs text-yellow-500">{result.failedCount} lines could not be parsed</p>
            )}
            {result.parseErrors.length > 0 && (
              <ul className="ml-3 mt-1 list-disc space-y-0.5 text-xs text-muted-foreground">
                {result.parseErrors.slice(0, 5).map((e, i) => <li key={i}>{e}</li>)}
                {result.parseErrors.length > 5 && <li>…and {result.parseErrors.length - 5} more</li>}
              </ul>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ── log detail ────────────────────────────────────────────────────────────────

function DetailRow({ label, value }: { label: string; value?: string | number | null }) {
  if (value === null || value === undefined || value === '') return null;
  return (
    <div className="grid grid-cols-[130px_1fr] gap-2 text-xs">
      <span className="text-muted-foreground">{label}</span>
      <span className="break-all font-mono text-foreground">{String(value)}</span>
    </div>
  );
}

function LogDetail({ entry, onClose }: { entry: LogEntry; onClose: () => void }) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border bg-muted/30 p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <LevelBadge level={entry.level} />
          <span className="font-mono text-xs text-muted-foreground">{fmtTsFull(entry.timestamp)}</span>
          <span className="text-xs text-muted-foreground">{entry.serviceName}</span>
        </div>
        <Button variant="ghost" size="icon" className="h-6 w-6 shrink-0" onClick={onClose}>
          <X className="h-4 w-4" />
        </Button>
      </div>

      <p className="font-mono text-sm leading-relaxed text-foreground">{entry.message}</p>

      <div className="space-y-1.5 border-t border-border pt-3">
        <DetailRow label="Format"         value={entry.format} />
        <DetailRow label="Trace ID"       value={entry.traceId} />
        <DetailRow label="Request ID"     value={entry.requestId} />
        <DetailRow label="Source IP"      value={entry.sourceIp} />
        <DetailRow label="HTTP Method"    value={entry.httpMethod} />
        <DetailRow label="HTTP Path"      value={entry.httpPath} />
        <DetailRow label="HTTP Status"    value={entry.httpStatus} />
        <DetailRow label="Response (ms)"  value={entry.responseTimeMs} />
        <DetailRow label="ID"             value={entry.id} />
      </div>

      {entry.rawLine && entry.rawLine !== entry.message && (
        <div className="space-y-1 border-t border-border pt-3">
          <p className="text-xs text-muted-foreground">Raw Line</p>
          <pre className="overflow-x-auto whitespace-pre-wrap break-all rounded bg-background p-2 font-mono text-xs text-muted-foreground">
            {entry.rawLine}
          </pre>
        </div>
      )}
    </div>
  );
}

// ── log row ───────────────────────────────────────────────────────────────────

function LogRow({ entry, expanded, onToggle }: { entry: LogEntry; expanded: boolean; onToggle: () => void }) {
  return (
    <div className={`border-b border-border/50 transition-colors ${LEVEL_ROW_BG[entry.level]}`}>
      <div
        className="flex cursor-pointer items-start gap-3 px-3 py-2 font-mono text-xs"
        onClick={onToggle}
        aria-expanded={expanded}
      >
        <span className="mt-0.5 shrink-0 text-muted-foreground">{fmtTs(entry.timestamp)}</span>
        <LevelBadge level={entry.level} />
        <span
          className="shrink-0 text-muted-foreground/70"
          style={{ minWidth: 120, maxWidth: 160, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
        >
          {entry.serviceName}
        </span>
        <span className="flex-1 truncate text-foreground">{entry.message}</span>
        {expanded
          ? <ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-muted-foreground" />
          : <ChevronRight className="mt-0.5 h-3 w-3 shrink-0 text-muted-foreground" />
        }
      </div>
      {expanded && (
        <div className="px-3 pb-3">
          <LogDetail entry={entry} onClose={onToggle} />
        </div>
      )}
    </div>
  );
}

// ── filter bar ────────────────────────────────────────────────────────────────

interface FilterBarProps {
  filters: LogSearchParams;
  services: string[];
  onChange: (patch: Partial<LogSearchParams>) => void;
  onClear: () => void;
}

function FilterBar({ filters, services, onChange, onClear }: FilterBarProps) {
  const hasFilters = !!(
    filters.serviceName || filters.level || filters.requestId ||
    filters.traceId     || filters.keyword || filters.start || filters.end
  );

  return (
    <div className="flex flex-wrap items-end gap-2">
      {/* service */}
      <div className="flex flex-col gap-1">
        <label className="text-xs text-muted-foreground">Service</label>
        <Select
          className="h-8 w-[160px] text-xs"
          value={filters.serviceName || ''}
          onChange={(e) => onChange({ serviceName: e.target.value || undefined })}
        >
          <option value="">All services</option>
          {services.map((s) => <option key={s} value={s}>{s}</option>)}
        </Select>
      </div>

      {/* level */}
      <div className="flex flex-col gap-1">
        <label className="text-xs text-muted-foreground">Level</label>
        <Select
          className="h-8 w-[110px] text-xs"
          value={filters.level || ''}
          onChange={(e) => onChange({ level: (e.target.value as LogLevel) || '' })}
        >
          <option value="">All levels</option>
          {LOG_LEVELS.map((l) => <option key={l} value={l}>{l}</option>)}
        </Select>
      </div>

      {/* request id */}
      <div className="flex flex-col gap-1">
        <label className="text-xs text-muted-foreground">Request ID</label>
        <Input
          className="h-8 w-[160px] text-xs"
          placeholder="req-abc123"
          value={filters.requestId || ''}
          onChange={(e) => onChange({ requestId: e.target.value || undefined })}
        />
      </div>

      {/* keyword */}
      <div className="flex flex-col gap-1">
        <label className="text-xs text-muted-foreground">Keyword</label>
        <Input
          className="h-8 w-[180px] text-xs"
          placeholder="Search message…"
          value={filters.keyword || ''}
          onChange={(e) => onChange({ keyword: e.target.value || undefined })}
        />
      </div>

      {/* date range */}
      <div className="flex flex-col gap-1">
        <label className="text-xs text-muted-foreground">From</label>
        <Input
          type="datetime-local"
          className="h-8 w-[185px] text-xs"
          value={filters.start || ''}
          onChange={(e) => onChange({ start: e.target.value || undefined })}
        />
      </div>
      <div className="flex flex-col gap-1">
        <label className="text-xs text-muted-foreground">To</label>
        <Input
          type="datetime-local"
          className="h-8 w-[185px] text-xs"
          value={filters.end || ''}
          onChange={(e) => onChange({ end: e.target.value || undefined })}
        />
      </div>

      {hasFilters && (
        <Button variant="ghost" size="sm" className="h-8 gap-1 self-end text-muted-foreground" onClick={onClear}>
          <X className="h-3.5 w-3.5" />
          Clear
        </Button>
      )}
    </div>
  );
}

// ── pagination ────────────────────────────────────────────────────────────────

function Pagination({
  page, totalPages, totalElements, onChange,
}: { page: number; totalPages: number; totalElements: number; onChange: (p: number) => void }) {
  if (totalPages <= 1) return null;
  return (
    <div className="flex items-center justify-between border-t border-border px-3 py-2 text-xs text-muted-foreground">
      <span>{totalElements.toLocaleString()} total entries</span>
      <div className="flex items-center gap-1">
        <Button variant="outline" size="sm" className="h-7 px-2" disabled={page === 0} onClick={() => onChange(0)}>«</Button>
        <Button variant="outline" size="sm" className="h-7 px-2" disabled={page === 0} onClick={() => onChange(page - 1)}>‹</Button>
        <span className="px-2">Page {page + 1} / {totalPages}</span>
        <Button variant="outline" size="sm" className="h-7 px-2" disabled={page >= totalPages - 1} onClick={() => onChange(page + 1)}>›</Button>
        <Button variant="outline" size="sm" className="h-7 px-2" disabled={page >= totalPages - 1} onClick={() => onChange(totalPages - 1)}>»</Button>
      </div>
    </div>
  );
}

// ── main page ─────────────────────────────────────────────────────────────────

const EMPTY_FILTERS: LogSearchParams = { page: 0, size: 50 };

export function LogsPage() {
  const [filters, setFilters]       = useState<LogSearchParams>(EMPTY_FILTERS);
  const [showUpload, setShowUpload] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch, isFetching } = useLogsList(filters);
  const { data: services = [] } = useDistinctLogServices();

  const updateFilters = (patch: Partial<LogSearchParams>) =>
    setFilters((prev) => ({ ...prev, ...patch, page: 0 }));

  const entries: LogEntry[] = data?.content ?? [];

  return (
    <div className="flex flex-col gap-4">
      {showUpload && <UploadPanel onClose={() => setShowUpload(false)} />}

      <Card className="flex flex-col overflow-hidden">
        <CardHeader className="border-b border-border pb-3">
          <div className="flex flex-col gap-3">
            {/* header */}
            <div className="flex items-center justify-between">
              <div>
                <CardTitle>Log Explorer</CardTitle>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {data
                    ? `${data.totalElements.toLocaleString()} entries${isFetching ? ' · refreshing…' : ''}`
                    : 'Search and explore ingested logs'}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="sm" className="gap-1.5" onClick={() => refetch()}>
                  <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} />
                  Refresh
                </Button>
                <Button size="sm" className="gap-1.5" onClick={() => setShowUpload((v) => !v)}>
                  <Upload className="h-3.5 w-3.5" />
                  {showUpload ? 'Hide Upload' : 'Upload Logs'}
                </Button>
              </div>
            </div>

            {/* filters */}
            <div className="flex flex-wrap items-start gap-2">
              <Filter className="mt-6 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              <FilterBar
                filters={filters}
                services={services}
                onChange={updateFilters}
                onClear={() => setFilters(EMPTY_FILTERS)}
              />
            </div>
          </div>
        </CardHeader>

        {/* column headings */}
        <div className="flex items-center gap-3 border-b border-border bg-muted/30 px-3 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          <span className="w-[68px]">Time</span>
          <span className="w-[52px]">Level</span>
          <span style={{ minWidth: 120, maxWidth: 160 }}>Service</span>
          <span className="flex-1">Message</span>
        </div>

        {/* loading */}
        {isLoading && (
          <div className="space-y-px">
            {Array.from({ length: 15 }).map((_, i) => (
              <div key={i} className="flex items-center gap-3 px-3 py-2">
                <Skeleton className="h-3 w-16" />
                <Skeleton className="h-5 w-12" />
                <Skeleton className="h-3 w-28" />
                <Skeleton className="h-3 flex-1" />
              </div>
            ))}
          </div>
        )}

        {/* error */}
        {isError && !isLoading && (
          <div className="p-6">
            <Alert variant="destructive">
              <AlertCircle className="h-4 w-4" />
              <AlertTitle>Failed to load logs</AlertTitle>
              <AlertDescription>
                {(error as Error)?.message ?? 'Unknown error'}
                <Button variant="link" size="sm" className="ml-2 h-auto p-0" onClick={() => refetch()}>
                  Retry
                </Button>
              </AlertDescription>
            </Alert>
          </div>
        )}

        {/* empty */}
        {!isLoading && !isError && entries.length === 0 && (
          <div className="flex flex-col items-center justify-center gap-3 py-16 text-muted-foreground">
            <Upload className="h-10 w-10 opacity-30" />
            <p className="font-medium">No log entries found</p>
            <p className="text-sm">Upload a log file or adjust your search filters</p>
            <Button variant="outline" size="sm" onClick={() => setShowUpload(true)}>
              Upload Logs
            </Button>
          </div>
        )}

        {/* rows */}
        {!isLoading && !isError && entries.map((entry) => (
          <LogRow
            key={entry.id}
            entry={entry}
            expanded={expandedId === entry.id}
            onToggle={() => setExpandedId((prev) => (prev === entry.id ? null : entry.id))}
          />
        ))}

        {/* pagination */}
        {data && (
          <Pagination
            page={data.page}
            totalPages={data.totalPages}
            totalElements={data.totalElements}
            onChange={(p) => setFilters((prev) => ({ ...prev, page: p }))}
          />
        )}
      </Card>

      {/* level legend */}
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span className="font-medium">Log levels:</span>
        {LOG_LEVELS.map((l) => (
          <Badge key={l} className={`text-[10px] ${LEVEL_BADGE_CLASS[l]}`}>{l}</Badge>
        ))}
      </div>
    </div>
  );
}
