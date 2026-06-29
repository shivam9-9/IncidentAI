/**
 * InvestigationTimeline — chronological event list for an investigation.
 */

import { formatDistanceToNow, format } from 'date-fns';
import {
  Activity, AlertCircle, Bot, CheckCircle2, Clock, User, Zap,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import type { TimelineEvent } from '@/types';

const EVENT_CONFIG: Record<string, { icon: React.ElementType; color: string }> = {
  INVESTIGATION_STARTED:   { icon: Zap,           color: 'text-blue-400' },
  AGENT_STARTED:           { icon: Bot,           color: 'text-violet-400' },
  AGENT_COMPLETED:         { icon: CheckCircle2,  color: 'text-emerald-400' },
  AGENT_ERROR:             { icon: AlertCircle,   color: 'text-red-400' },
  HUMAN_APPROVAL_REQUIRED: { icon: Clock,         color: 'text-amber-400' },
  HUMAN_DECISION:          { icon: User,          color: 'text-sky-400' },
  INVESTIGATION_COMPLETED: { icon: CheckCircle2,  color: 'text-emerald-500' },
  DEFAULT:                 { icon: Activity,      color: 'text-muted-foreground' },
};

const ACTOR_ICONS = {
  AGENT:  Bot,
  USER:   User,
  SYSTEM: Activity,
};

interface Props {
  events: TimelineEvent[];
  compact?: boolean;
}

export function InvestigationTimeline({ events, compact = false }: Props) {
  if (events.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground text-sm">
        No timeline events yet.
      </div>
    );
  }

  return (
    <div className="relative">
      {/* Vertical line */}
      <div className="absolute left-5 top-0 bottom-0 w-px bg-border" />

      <div className="space-y-0">
        {events.map((event) => {
          const cfg = EVENT_CONFIG[event.eventType] ?? EVENT_CONFIG.DEFAULT;
          const Icon = cfg.icon;
          const ActorIcon = ACTOR_ICONS[event.actorType] ?? Activity;
          return (
            <div
              key={event.id}
              className={cn('relative flex gap-4', compact ? 'py-2' : 'py-3')}
            >
              {/* Icon bubble */}
              <div
                className={cn(
                  'relative z-10 flex h-10 w-10 shrink-0 items-center justify-center rounded-full border-2 bg-background',
                  cfg.color.replace('text-', 'border-'),
                )}
              >
                <Icon className={cn('h-4 w-4', cfg.color)} />
              </div>

              {/* Content */}
              <div className="flex-1 min-w-0 pb-2">
                <div className="flex items-start justify-between gap-2 flex-wrap">
                  <div className="min-w-0">
                    <p className={cn('font-medium text-foreground', compact ? 'text-xs' : 'text-sm')}>
                      {event.title}
                    </p>
                    {event.description && !compact && (
                      <p className="text-xs text-muted-foreground mt-0.5 line-clamp-2">
                        {event.description}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-col items-end gap-0.5 shrink-0">
                    <span className="text-[10px] text-muted-foreground whitespace-nowrap">
                      {formatDistanceToNow(new Date(event.occurredAt), { addSuffix: true })}
                    </span>
                    {!compact && (
                      <span className="text-[10px] text-muted-foreground/60">
                        {format(new Date(event.occurredAt), 'HH:mm:ss')}
                      </span>
                    )}
                  </div>
                </div>

                {/* Meta row */}
                {!compact && (
                  <div className="flex items-center gap-3 mt-1.5 flex-wrap">
                    <span className="flex items-center gap-1 text-[10px] text-muted-foreground">
                      <ActorIcon className="h-3 w-3" />
                      <span className="capitalize">{event.actor}</span>
                    </span>
                    {event.phase && (
                      <span className="text-[10px] text-muted-foreground bg-muted rounded-full px-2 py-0.5">
                        {event.phase}
                      </span>
                    )}
                    {event.confidence !== undefined && (
                      <span className="text-[10px] text-muted-foreground">
                        Confidence: <strong className="text-foreground">{Math.round(event.confidence * 100)}%</strong>
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
