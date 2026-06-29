/**
 * AgentWorkflowGraph — SVG-based visualization of the multi-agent pipeline.
 *
 * Shows a left-to-right directed graph:
 *
 *  Incident Commander
 *      ├── Log Investigator ──────────┐
 *      ├── Metrics Investigator ──────┤── Root Cause Specialist
 *      └── Database Investigator ─────┘         │
 *                                         Human Approval
 *                                               │
 *                                      Remediation Specialist
 */

import { cn } from '@/lib/utils';
import type { AgentStatus } from '@/types';
import {
  Activity, AlertCircle, Bot, Brain, CheckCircle2, CircleDot,
  Clock, Database, GitMerge, ScrollText, Settings, User,
} from 'lucide-react';


const STATUS_TEXT: Record<AgentStatus, string> = {
  pending:   'text-muted-foreground',
  running:   'text-blue-400',
  completed: 'text-emerald-400',
  failed:    'text-red-400',
};

const STATUS_RING: Record<AgentStatus, string> = {
  pending:   'border-border bg-muted text-muted-foreground',
  running:   'border-blue-400/50 bg-blue-400/10 text-blue-400 animate-pulse',
  completed: 'border-emerald-400/50 bg-emerald-400/10 text-emerald-400',
  failed:    'border-red-400/50 bg-red-400/10 text-red-400',
};

function StatusIcon({ status }: { status: AgentStatus }) {
  const props = { className: 'h-3.5 w-3.5 shrink-0' };
  if (status === 'completed') return <CheckCircle2 {...props} className={cn(props.className, 'text-emerald-400')} />;
  if (status === 'running')   return <Clock {...props} className={cn(props.className, 'text-blue-400')} />;
  if (status === 'failed')    return <AlertCircle {...props} className={cn(props.className, 'text-red-400')} />;
  return <CircleDot {...props} className={cn(props.className, 'text-muted-foreground')} />;
}

function AgentCard({
  label, role, status, confidence, durationMs, icon: Icon,
}: {
  id?: string;
  label: string;
  role: string;
  status: AgentStatus;
  confidence?: number;
  durationMs?: number;
  icon: React.ElementType;
}) {
  return (
    <div
      className={cn(
        'relative flex flex-col gap-1.5 rounded-xl border p-3 w-36 shadow-sm transition-all',
        STATUS_RING[status],
      )}
    >
      <div className="flex items-center gap-2">
        <div className={cn('rounded-lg p-1.5 border', STATUS_RING[status])}>
          <Icon className="h-3.5 w-3.5" />
        </div>
        <StatusIcon status={status} />
      </div>
      <div>
        <p className="text-xs font-semibold leading-tight">{label}</p>
        <p className="text-[10px] text-muted-foreground mt-0.5">{role}</p>
      </div>
      <div className="flex items-center justify-between text-[10px] text-muted-foreground">
        {confidence !== undefined && (
          <span className={cn('font-medium', STATUS_TEXT[status])}>
            {Math.round(confidence * 100)}%
          </span>
        )}
        {durationMs !== undefined && (
          <span>{durationMs > 1000 ? `${(durationMs / 1000).toFixed(1)}s` : `${durationMs}ms`}</span>
        )}
      </div>
      {/* Confidence bar */}
      {confidence !== undefined && (
        <div className="h-0.5 w-full rounded-full bg-secondary overflow-hidden">
          <div
            className={cn('h-full rounded-full transition-all', {
              'bg-emerald-400': confidence >= 0.8,
              'bg-blue-400':    confidence >= 0.6 && confidence < 0.8,
              'bg-amber-400':   confidence >= 0.4 && confidence < 0.6,
              'bg-red-400':     confidence < 0.4,
            })}
            style={{ width: `${confidence * 100}%` }}
          />
        </div>
      )}
    </div>
  );
}

const BRANCH_ARROW = (
  <div className="flex flex-col items-center gap-0">
    <div className="h-4 w-px bg-border" />
    <svg width="8" height="8" viewBox="0 0 8 8" className="fill-border">
      <path d="M4 0L8 8H0z" />
    </svg>
  </div>
);

interface Props {
  completedAgents?: string[];
  phase?: string;
  confidenceScores?: Record<string, number>;
}

const agentIcon: Record<string, React.ElementType> = {
  incident_commander:    Brain,
  log_investigator:      ScrollText,
  metrics_investigator:  Activity,
  database_investigator: Database,
  root_cause_specialist: GitMerge,
  human_approval:        User,
  remediation_specialist:Settings,
};

function getStatus(agentId: string, completedAgents: string[], phase: string): AgentStatus {
  const normalized = agentId.replace(/_/g, ' ').toLowerCase();
  const isCompleted = completedAgents.some((a) => a.toLowerCase() === agentId.toLowerCase() || a.replace(/_/g, ' ').toLowerCase() === normalized);
  if (isCompleted) return 'completed';
  if (phase === 'TRIAGE' && agentId === 'incident_commander') return 'running';
  if (phase === 'INVESTIGATION' && ['log_investigator', 'metrics_investigator'].includes(agentId)) return 'running';
  return 'pending';
}

export function AgentWorkflowGraph({ completedAgents = [], phase = 'TRIAGE', confidenceScores = {} }: Props) {
  function nodeStatus(id: string) { return getStatus(id, completedAgents, phase); }

  return (
    <div className="overflow-x-auto pb-2">
      <div className="inline-flex flex-col items-center gap-2 min-w-[600px] py-4">

        {/* Row 1: Commander */}
        <div className="flex justify-center">
          <AgentCard
            id="incident_commander"
            label="Incident Commander"
            role="Triage & routing"
            status={nodeStatus('incident_commander')}
            confidence={confidenceScores['incident_commander']}
            icon={Brain}
          />
        </div>

        {/* Branching arrow */}
        <div className="flex flex-col items-center">
          <div className="h-4 w-px bg-border" />
          <div className="h-px w-[340px] bg-border" />
          <div className="flex justify-between w-[340px]">
            {['log', 'metrics', 'database'].map((_, i) => (
              <div key={i} className="flex flex-col items-center">
                <div className="h-px w-px" />
                {BRANCH_ARROW}
              </div>
            ))}
          </div>
        </div>

        {/* Row 2: Investigators */}
        <div className="flex items-start gap-4">
          {([
            { id: 'log_investigator',      label: 'Log Investigator',     role: 'Anomaly detection' },
            { id: 'metrics_investigator',  label: 'Metrics Investigator', role: 'Performance analysis' },
            { id: 'database_investigator', label: 'DB Investigator',      role: 'Query & pool analysis' },
          ] as const).map(({ id, label, role }) => (
            <AgentCard
              key={id}
              id={id}
              label={label}
              role={role}
              status={nodeStatus(id)}
              confidence={confidenceScores[id]}
              icon={agentIcon[id] ?? Bot}
            />
          ))}
        </div>

        {/* Merge arrows */}
        <div className="flex flex-col items-center">
          <div className="flex justify-between w-[340px]">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex flex-col items-center">
                <div className="h-3 w-px bg-border" />
              </div>
            ))}
          </div>
          <div className="h-px w-[340px] bg-border" />
          <div className="flex flex-col items-center">
            {BRANCH_ARROW}
          </div>
        </div>

        {/* Row 3: Root Cause Specialist */}
        <div className="flex items-center gap-2">
          <AgentCard
            id="root_cause_specialist"
            label="Root Cause Specialist"
            role="Evidence synthesis"
            status={nodeStatus('root_cause_specialist')}
            confidence={confidenceScores['root_cause_specialist']}
            icon={GitMerge}
          />
        </div>

        {BRANCH_ARROW}

        {/* Row 4: Human Approval */}
        <div
          className={cn(
            'flex flex-col gap-1.5 rounded-xl border p-3 w-36 shadow-sm',
            phase === 'AWAITING_APPROVAL'
              ? 'border-amber-400/50 bg-amber-400/10 text-amber-400'
              : nodeStatus('human_approval') === 'completed'
              ? 'border-emerald-400/50 bg-emerald-400/10'
              : 'border-border bg-muted',
          )}
        >
          <div className="flex items-center gap-2">
            <div className="rounded-lg p-1.5 border border-current bg-current/10">
              <User className="h-3.5 w-3.5" />
            </div>
            <StatusIcon status={phase === 'AWAITING_APPROVAL' ? 'running' : nodeStatus('human_approval')} />
          </div>
          <p className="text-xs font-semibold">Human Approval</p>
          <p className="text-[10px] text-muted-foreground">RCA review gate</p>
        </div>

        {BRANCH_ARROW}

        {/* Row 5: Remediation Specialist */}
        <AgentCard
          id="remediation_specialist"
          label="Remediation Specialist"
          role="Report & recommendations"
          status={nodeStatus('remediation_specialist')}
          confidence={confidenceScores['remediation_specialist']}
          icon={Settings}
        />
      </div>
    </div>
  );
}
