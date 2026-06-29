/**
 * ReasoningViewer — expandable list of agent reasoning steps.
 * Shows the exact observations, hypotheses, LLM calls, and conclusions
 * that led to the RCA.
 */

import { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import {
  Activity, AlertCircle, BrainCircuit, Cpu, Eye,
  MessageSquare, Sparkles, Wrench,
} from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';

import { cn } from '@/lib/utils';
import type { ReasoningStep, StepType } from '@/types';
import { ScrollArea } from '@/components/ui/scroll-area';

const STEP_CONFIG: Record<StepType, { icon: React.ElementType; color: string; bg: string }> = {
  OBSERVATION:   { icon: Eye,          color: 'text-sky-400',     bg: 'bg-sky-400/10' },
  HYPOTHESIS:    { icon: BrainCircuit, color: 'text-violet-400',  bg: 'bg-violet-400/10' },
  ANALYSIS:      { icon: Cpu,          color: 'text-blue-400',    bg: 'bg-blue-400/10' },
  LLM_CALL:      { icon: Sparkles,     color: 'text-indigo-400',  bg: 'bg-indigo-400/10' },
  TOOL_USE:      { icon: Wrench,       color: 'text-amber-400',   bg: 'bg-amber-400/10' },
  COMMUNICATION: { icon: MessageSquare,color: 'text-emerald-400', bg: 'bg-emerald-400/10' },
  CONCLUSION:    { icon: Activity,     color: 'text-green-400',   bg: 'bg-green-400/10' },
  ERROR:         { icon: AlertCircle,  color: 'text-red-400',     bg: 'bg-red-400/10' },
};

function StepRow({ step }: { step: ReasoningStep }) {
  const [open, setOpen] = useState(false);
  const cfg = STEP_CONFIG[step.step_type];
  const Icon = cfg.icon;

  return (
    <div className="border border-border rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-start gap-3 w-full p-3 text-left hover:bg-muted/30 transition-colors"
      >
        {/* Step type icon */}
        <div className={cn('rounded-md p-1.5 shrink-0 mt-0.5', cfg.bg)}>
          <Icon className={cn('h-3.5 w-3.5', cfg.color)} />
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={cn('text-[10px] font-semibold uppercase tracking-wide', cfg.color)}>
              {step.step_type}
            </span>
            <span className="text-xs font-medium text-foreground">{step.title}</span>
          </div>
          {!open && (
            <p className="text-xs text-muted-foreground mt-0.5 line-clamp-1">{step.content}</p>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {step.confidence !== undefined && (
            <span className="text-[10px] text-muted-foreground tabular-nums">
              {Math.round(step.confidence * 100)}%
            </span>
          )}
          {step.duration_ms !== undefined && (
            <span className="text-[10px] text-muted-foreground tabular-nums">
              {step.duration_ms > 1000 ? `${(step.duration_ms / 1000).toFixed(1)}s` : `${step.duration_ms}ms`}
            </span>
          )}
          {open ? (
            <ChevronDown className="h-4 w-4 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-4 w-4 text-muted-foreground" />
          )}
        </div>
      </button>

      {open && (
        <div className="border-t border-border bg-muted/20 px-3 py-2.5">
          <pre className="text-xs text-foreground/80 whitespace-pre-wrap break-words font-mono leading-relaxed">
            {step.content}
          </pre>
          {step.metadata && Object.keys(step.metadata).length > 0 && (
            <div className="mt-2 pt-2 border-t border-border/50">
              <p className="text-[10px] text-muted-foreground uppercase tracking-wide mb-1">Metadata</p>
              <pre className="text-[11px] text-muted-foreground">{JSON.stringify(step.metadata, null, 2)}</pre>
            </div>
          )}
          <p className="text-[10px] text-muted-foreground mt-2">
            {formatDistanceToNow(new Date(step.timestamp), { addSuffix: true })}
          </p>
        </div>
      )}
    </div>
  );
}

interface Props {
  traces: Record<string, {
    steps: ReasoningStep[];
    status: string;
    final_confidence?: number;
    total_duration_ms?: number;
  }>;
}

export function ReasoningViewer({ traces }: Props) {
  const [selectedAgent, setSelectedAgent] = useState<string | null>(
    Object.keys(traces)[0] ?? null,
  );

  const agents = Object.entries(traces);
  if (agents.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground text-sm">
        No reasoning traces available.
      </div>
    );
  }

  const currentTrace = selectedAgent ? traces[selectedAgent] : null;

  return (
    <div className="grid grid-cols-[180px_1fr] gap-4 h-[400px]">
      {/* Agent sidebar */}
      <div className="flex flex-col gap-1 border-r border-border pr-3 overflow-y-auto">
        {agents.map(([name, trace]) => (
          <button
            key={name}
            onClick={() => setSelectedAgent(name)}
            className={cn(
              'text-left rounded-lg px-2.5 py-2 text-xs transition-colors',
              selectedAgent === name
                ? 'bg-primary/10 text-primary border border-primary/20'
                : 'hover:bg-muted text-muted-foreground',
            )}
          >
            <p className="font-medium capitalize leading-tight">
              {name.replace(/_/g, ' ')}
            </p>
            <div className="flex items-center gap-2 mt-1">
              <span
                className={cn('h-1.5 w-1.5 rounded-full', {
                  'bg-emerald-400': trace.status === 'completed',
                  'bg-blue-400 animate-pulse': trace.status === 'in_progress',
                  'bg-red-400': trace.status === 'failed',
                })}
              />
              <span className="text-[10px]">{trace.steps.length} steps</span>
            </div>
          </button>
        ))}
      </div>

      {/* Steps */}
      <div className="flex flex-col gap-2 overflow-hidden">
        {currentTrace && (
          <>
            <div className="flex items-center justify-between text-xs text-muted-foreground shrink-0">
              <span className="capitalize font-medium">{selectedAgent?.replace(/_/g, ' ')}</span>
              <div className="flex items-center gap-3">
                {currentTrace.final_confidence !== undefined && (
                  <span>Confidence: <strong>{Math.round(currentTrace.final_confidence * 100)}%</strong></span>
                )}
                {currentTrace.total_duration_ms !== undefined && (
                  <span>{(currentTrace.total_duration_ms / 1000).toFixed(1)}s total</span>
                )}
              </div>
            </div>
            <ScrollArea className="flex-1">
              <div className="space-y-2 pr-2">
                {currentTrace.steps.map((step) => (
                  <StepRow key={step.id} step={step} />
                ))}
              </div>
            </ScrollArea>
          </>
        )}
      </div>
    </div>
  );
}
