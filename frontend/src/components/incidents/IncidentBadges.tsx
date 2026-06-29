import { AlertCircle, AlertTriangle, CheckCircle2, Circle, Clock, Flame, Shield, XCircle, Zap } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { IncidentSeverity, IncidentStatus, InvestigationStatus } from '@/types';

// ── Severity ──────────────────────────────────────────────────────────────────

const SEVERITY_CONFIG = {
  CRITICAL: { label: 'Critical', icon: Flame,         className: 'bg-red-500/15 text-red-500 border-red-500/30' },
  HIGH:     { label: 'High',     icon: AlertCircle,   className: 'bg-orange-500/15 text-orange-500 border-orange-500/30' },
  MEDIUM:   { label: 'Medium',   icon: AlertTriangle, className: 'bg-amber-500/15 text-amber-500 border-amber-500/30' },
  LOW:      { label: 'Low',      icon: Shield,        className: 'bg-blue-500/15 text-blue-400 border-blue-500/30' },
} as const;

export function SeverityBadge({ severity }: { severity: IncidentSeverity }) {
  const cfg = SEVERITY_CONFIG[severity] ?? SEVERITY_CONFIG.LOW;
  const Icon = cfg.icon;
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-semibold',
        cfg.className,
      )}
    >
      <Icon className="h-3 w-3" />
      {cfg.label}
    </span>
  );
}

export function SeverityDot({ severity }: { severity: IncidentSeverity }) {
  const colors: Record<IncidentSeverity, string> = {
    CRITICAL: 'bg-red-500',
    HIGH:     'bg-orange-500',
    MEDIUM:   'bg-amber-500',
    LOW:      'bg-blue-500',
  };
  return (
    <span className={cn('inline-block h-2.5 w-2.5 rounded-full shrink-0', colors[severity])} />
  );
}

// ── Incident status ───────────────────────────────────────────────────────────

const STATUS_CONFIG = {
  OPEN:         { label: 'Open',        icon: Circle,       className: 'bg-red-500/10 text-red-400 border-red-500/20' },
  INVESTIGATING:{ label: 'Investigating',icon: Clock,       className: 'bg-yellow-500/10 text-yellow-400 border-yellow-500/20' },
  MITIGATED:    { label: 'Mitigated',   icon: Zap,          className: 'bg-blue-500/10 text-blue-400 border-blue-500/20' },
  RESOLVED:     { label: 'Resolved',    icon: CheckCircle2, className: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' },
  CLOSED:       { label: 'Closed',      icon: XCircle,      className: 'bg-muted text-muted-foreground border-border' },
} as const;

export function StatusBadge({ status }: { status: IncidentStatus }) {
  const cfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.OPEN;
  const Icon = cfg.icon;
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium',
        cfg.className,
      )}
    >
      <Icon className="h-3 w-3" />
      {cfg.label}
    </span>
  );
}

// ── Investigation status ──────────────────────────────────────────────────────

const INV_STATUS_CONFIG = {
  PENDING:           { label: 'Pending',         className: 'bg-muted text-muted-foreground border-border' },
  RUNNING:           { label: 'Running',         className: 'bg-blue-500/10 text-blue-400 border-blue-500/20' },
  AWAITING_APPROVAL: { label: 'Needs Approval',  className: 'bg-yellow-500/10 text-yellow-400 border-yellow-500/20' },
  COMPLETED:         { label: 'Completed',       className: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20' },
  FAILED:            { label: 'Failed',          className: 'bg-red-500/10 text-red-400 border-red-500/20' },
  CANCELLED:         { label: 'Cancelled',       className: 'bg-muted text-muted-foreground border-border' },
} as const;

export function InvestigationStatusBadge({ status }: { status: InvestigationStatus | string }) {
  const cfg = INV_STATUS_CONFIG[status as InvestigationStatus] ?? {
    label: status, className: 'bg-muted text-muted-foreground border-border',
  };
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium',
        cfg.className,
        status === 'RUNNING' && 'animate-pulse',
      )}
    >
      {cfg.label}
    </span>
  );
}

// ── Confidence meter ──────────────────────────────────────────────────────────

export function ConfidenceMeter({ value, showLabel = true }: { value: number; showLabel?: boolean }) {
  const pct = Math.round(value * 100);
  const color =
    pct >= 80 ? 'bg-emerald-500' :
    pct >= 60 ? 'bg-blue-500' :
    pct >= 40 ? 'bg-amber-500' :
    'bg-red-500';

  return (
    <div className="flex items-center gap-2 w-full">
      <div className="flex-1 h-1.5 rounded-full bg-secondary overflow-hidden">
        <div
          className={cn('h-full rounded-full transition-all', color)}
          style={{ width: `${pct}%` }}
        />
      </div>
      {showLabel && <span className="text-xs tabular-nums text-muted-foreground w-8 text-right">{pct}%</span>}
    </div>
  );
}
