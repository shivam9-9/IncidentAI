import { useState } from 'react';
import {
  Bot, Brain, Cpu, Play, RefreshCw, RotateCcw, Search, Sparkles,
} from 'lucide-react';

import { AgentWorkflowGraph } from '@/components/investigations/AgentWorkflowGraph';
import { ReasoningViewer } from '@/components/investigations/ReasoningViewer';
import { ConfidenceMeter, InvestigationStatusBadge } from '@/components/incidents/IncidentBadges';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import { useStartInvestigation, useReasoningTraces, useReplayInvestigation } from '@/hooks/useInvestigations';
import type { InvestigationResult } from '@/types';
import { cn } from '@/lib/utils';

// ── Demo: completed mock investigation ────────────────────────────────────────
const DEMO_RESULT: InvestigationResult = {
  investigation_id: 'demo-inv-001',
  status: 'COMPLETED',
  investigation_phase: 'COMPLETE',
  completed_agents: [
    'incident_commander', 'log_investigator', 'metrics_investigator',
    'database_investigator', 'root_cause_specialist', 'remediation_specialist',
  ],
  root_cause_analysis: {
    primary_cause: 'Database connection pool exhaustion caused by a slow query in the orders service that blocked connections for 45+ seconds, compounded by a traffic spike (3.2× baseline).',
    confidence: 0.87,
    contributing_factors: [
      'Connection pool limit set too low (max=20) for current traffic',
      'Missing index on orders.created_at causing full table scans',
      'No circuit breaker configured for downstream DB calls',
    ],
    immediate_actions: [
      'Restart the orders service to clear stale connections',
      'Increase DB connection pool to 50',
      'Kill long-running queries (>30s)',
    ],
  },
  recommendations: [
    'Add index on orders(created_at, status) — estimated 10× query speedup',
    'Implement circuit breaker with 5s timeout on DB calls',
    'Set connection pool max=50, min=10, idle timeout=30s',
    'Add slow query monitoring alert (>1s threshold)',
    'Consider read replica for reporting queries',
  ],
  log_analysis: { severity: 'HIGH', confidence: 0.82, anomaly_count: 47, summary: '47 DB timeout errors detected in 8-minute window. 3 distinct error patterns.' },
  metrics_analysis: { severity: 'HIGH', confidence: 0.79, spike_count: 3, summary: 'CPU: 94% peak, DB response time: 12s avg (norm: 0.3s), Error rate: 38%' },
  agent_notes: [
    { id: '1', from_agent: 'log_investigator', to_agent: 'root_cause_specialist', content: 'Pattern: repeated "Connection pool exhausted" errors starting 10:42:15 UTC. Correlates with deploy at 10:40.', note_type: 'ALERT', priority: 'HIGH', timestamp: new Date().toISOString() },
    { id: '2', from_agent: 'metrics_investigator', to_agent: 'root_cause_specialist', content: 'DB response time spiked from 0.3s to 12s at 10:42 UTC. CPU and memory stable — rules out resource exhaustion.', note_type: 'FINDING', priority: 'HIGH', timestamp: new Date().toISOString() },
  ],
};

const DEMO_TRACES = {
  incident_commander: {
    investigation_id: 'demo-inv-001', agent_name: 'incident_commander', status: 'completed' as const,
    final_confidence: 0.91, total_duration_ms: 1240,
    steps: [
      { id: '1', investigation_id: 'demo-inv-001', agent_name: 'incident_commander', step_index: 0, step_type: 'OBSERVATION' as const, title: 'Incident triage', content: 'Received HIGH severity incident: "DB Timeout - Orders Service". Service: payments-api. Classifying...', timestamp: new Date().toISOString() },
      { id: '2', investigation_id: 'demo-inv-001', agent_name: 'incident_commander', step_index: 1, step_type: 'LLM_CALL' as const, title: 'Investigation planning', content: 'PROMPT: Classify this incident and determine required investigators...\n\nRESPONSE: db_timeout | investigators_needed: [log, metrics, database] | db_investigation_likely: true', duration_ms: 890, timestamp: new Date().toISOString() },
      { id: '3', investigation_id: 'demo-inv-001', agent_name: 'incident_commander', step_index: 2, step_type: 'CONCLUSION' as const, title: 'Routing to investigators', content: 'Dispatching log_investigator, metrics_investigator, database_investigator in parallel.', confidence: 0.91, timestamp: new Date().toISOString() },
    ],
  },
  log_investigator: {
    investigation_id: 'demo-inv-001', agent_name: 'log_investigator', status: 'completed' as const,
    final_confidence: 0.82, total_duration_ms: 2100,
    steps: [
      { id: '4', investigation_id: 'demo-inv-001', agent_name: 'log_investigator', step_index: 0, step_type: 'ANALYSIS' as const, title: 'Log anomaly detection', content: 'Ran 5 detectors: error_spike, timeout_detector, db_error_detector, repeated_errors, response_time.\n\nFindings: 47 DB timeout errors, 3 error spikes, 2 timeout patterns detected.', confidence: 0.82, duration_ms: 1200, timestamp: new Date().toISOString() },
      { id: '5', investigation_id: 'demo-inv-001', agent_name: 'log_investigator', step_index: 1, step_type: 'COMMUNICATION' as const, title: 'Note → root_cause_specialist [ALERT]', content: 'Pattern: repeated "Connection pool exhausted" errors starting 10:42:15 UTC.', timestamp: new Date().toISOString() },
    ],
  },
};

// ── Start investigation form ───────────────────────────────────────────────────

function StartInvestigationCard({ onResult }: { onResult: (r: InvestigationResult) => void }) {
  const [form, setForm] = useState({
    incident_title: '',
    service_name: '',
    severity: 'HIGH',
    incident_description: '',
  });
  const { mutateAsync, isPending } = useStartInvestigation();

  async function submit() {
    if (!form.incident_title || !form.service_name) return;
    const result = await mutateAsync(form);
    onResult(result);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base flex items-center gap-2">
          <Play className="h-4 w-4 text-primary" />
          Start New Investigation
        </CardTitle>
        <CardDescription>Run the full multi-agent RCA pipeline against an incident</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-xs text-muted-foreground mb-1 block">Incident Title *</label>
            <Input
              placeholder="e.g. DB Timeout - Orders Service"
              value={form.incident_title}
              onChange={(e) => setForm((f) => ({ ...f, incident_title: e.target.value }))}
              className="h-8 text-sm"
            />
          </div>
          <div>
            <label className="text-xs text-muted-foreground mb-1 block">Service *</label>
            <Input
              placeholder="e.g. payments-api"
              value={form.service_name}
              onChange={(e) => setForm((f) => ({ ...f, service_name: e.target.value }))}
              className="h-8 text-sm"
            />
          </div>
        </div>
        <div>
          <label className="text-xs text-muted-foreground mb-1 block">Description</label>
          <Input
            placeholder="Describe the incident..."
            value={form.incident_description}
            onChange={(e) => setForm((f) => ({ ...f, incident_description: e.target.value }))}
            className="h-8 text-sm"
          />
        </div>
        <div className="flex gap-2">
          <Button onClick={submit} disabled={isPending || !form.incident_title || !form.service_name} className="flex-1">
            {isPending ? (
              <><RefreshCw className="mr-2 h-4 w-4 animate-spin" />Running agents...</>
            ) : (
              <><Play className="mr-2 h-4 w-4" />Start Investigation</>
            )}
          </Button>
          <Button variant="outline" onClick={() => onResult(DEMO_RESULT)}>
            Load Demo
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Result panel ───────────────────────────────────────────────────────────────

function ResultPanel({ result }: { result: InvestigationResult }) {
  const { data: traces } = useReasoningTraces(result.investigation_id, true);

  const confidence = result.root_cause_analysis?.confidence ?? 0;
  const confidenceScores: Record<string, number> = {
    log_analysis:      result.log_analysis?.confidence ?? 0,
    metrics_analysis:  result.metrics_analysis?.confidence ?? 0,
    root_cause_analysis: confidence,
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <p className="text-xs text-muted-foreground">Investigation ID</p>
          <p className="text-sm font-mono text-foreground/80">{result.investigation_id}</p>
        </div>
        <InvestigationStatusBadge status={result.status} />
      </div>

      <Tabs defaultValue="workflow">
        <TabsList className="w-full">
          <TabsTrigger value="workflow" className="flex-1"><Brain className="mr-1 h-3.5 w-3.5" />Workflow</TabsTrigger>
          <TabsTrigger value="rca"      className="flex-1"><Search className="mr-1 h-3.5 w-3.5" />Root Cause</TabsTrigger>
          <TabsTrigger value="reasoning" className="flex-1"><Sparkles className="mr-1 h-3.5 w-3.5" />Reasoning</TabsTrigger>
          <TabsTrigger value="notes"    className="flex-1"><Bot className="mr-1 h-3.5 w-3.5" />Agent Notes</TabsTrigger>
        </TabsList>

        {/* Workflow tab */}
        <TabsContent value="workflow">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Agent Workflow</CardTitle>
              <CardDescription>Multi-agent investigation pipeline execution</CardDescription>
            </CardHeader>
            <CardContent>
              <AgentWorkflowGraph
                completedAgents={result.completed_agents}
                phase={result.investigation_phase}
                confidenceScores={confidenceScores}
              />
            </CardContent>
          </Card>
        </TabsContent>

        {/* RCA tab */}
        <TabsContent value="rca">
          {result.root_cause_analysis && (
            <div className="space-y-3">
              <Card>
                <CardContent className="pt-4 space-y-3">
                  <div>
                    <p className="text-xs text-muted-foreground uppercase tracking-wide mb-1">Primary Root Cause</p>
                    <p className="text-sm font-medium leading-relaxed text-foreground">
                      {result.root_cause_analysis.primary_cause}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground mb-1">Overall Confidence</p>
                    <ConfidenceMeter value={confidence} />
                  </div>
                </CardContent>
              </Card>

              {result.root_cause_analysis.contributing_factors && (
                <Card>
                  <CardHeader className="pb-2"><CardTitle className="text-sm">Contributing Factors</CardTitle></CardHeader>
                  <CardContent className="pt-0">
                    <ul className="space-y-1.5">
                      {result.root_cause_analysis.contributing_factors.map((f, i) => (
                        <li key={i} className="flex items-start gap-2 text-sm">
                          <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-amber-400 shrink-0" />
                          {f}
                        </li>
                      ))}
                    </ul>
                  </CardContent>
                </Card>
              )}

              {result.recommendations && (
                <Card>
                  <CardHeader className="pb-2"><CardTitle className="text-sm">Recommendations</CardTitle></CardHeader>
                  <CardContent className="pt-0">
                    <ol className="space-y-1.5">
                      {result.recommendations.map((r, i) => (
                        <li key={i} className="flex items-start gap-2 text-sm">
                          <span className="text-xs text-primary font-bold tabular-nums mt-0.5 w-5 shrink-0">{i + 1}.</span>
                          {r}
                        </li>
                      ))}
                    </ol>
                  </CardContent>
                </Card>
              )}
            </div>
          )}
        </TabsContent>

        {/* Reasoning tab */}
        <TabsContent value="reasoning">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-indigo-400" />
                Agent Reasoning Traces
              </CardTitle>
              <CardDescription>Step-by-step reasoning for each agent</CardDescription>
            </CardHeader>
            <CardContent>
              <ReasoningViewer traces={traces?.agents ?? DEMO_TRACES} />
            </CardContent>
          </Card>
        </TabsContent>

        {/* Agent notes tab */}
        <TabsContent value="notes">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Agent-to-Agent Notes</CardTitle>
              <CardDescription>Inter-agent communication during investigation</CardDescription>
            </CardHeader>
            <CardContent>
              <ScrollArea className="h-[360px]">
                <div className="space-y-2">
                  {(result.agent_notes ?? []).map((note) => (
                    <div
                      key={note.id}
                      className={cn('rounded-lg border p-3 text-sm', {
                        'border-red-500/20 bg-red-500/5':    note.priority === 'CRITICAL' || note.priority === 'HIGH',
                        'border-amber-500/20 bg-amber-500/5': note.priority === 'MEDIUM',
                        'border-border bg-muted/20':          note.priority === 'LOW',
                      })}
                    >
                      <div className="flex items-center gap-2 mb-1.5 text-xs text-muted-foreground">
                        <span className="font-medium text-foreground capitalize">
                          {note.from_agent.replace(/_/g, ' ')}
                        </span>
                        <span>→</span>
                        <span className="capitalize">{note.to_agent.replace(/_/g, ' ')}</span>
                        <span className={cn('ml-auto rounded-full px-1.5 py-0.5 font-medium border text-[10px]', {
                          'text-red-400 border-red-400/30 bg-red-400/10':       note.note_type === 'ALERT',
                          'text-blue-400 border-blue-400/30 bg-blue-400/10':    note.note_type === 'FINDING',
                          'text-emerald-400 border-emerald-400/30 bg-emerald-400/10': note.note_type === 'HANDOFF',
                          'text-muted-foreground border-border':                 true,
                        })}>{note.note_type}</span>
                      </div>
                      <p className="text-foreground/80">{note.content}</p>
                    </div>
                  ))}
                  {(!result.agent_notes || result.agent_notes.length === 0) && (
                    <div className="text-center py-8 text-muted-foreground text-sm">No agent notes available.</div>
                  )}
                </div>
              </ScrollArea>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

// ── Page ───────────────────────────────────────────────────────────────────────

export function InvestigationsPage() {
  const [result, setResult] = useState<InvestigationResult | null>(null);
  const { mutateAsync: replay, isPending: isReplaying } = useReplayInvestigation();

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold">AI Investigations</h2>
          <p className="text-sm text-muted-foreground mt-0.5">Multi-agent root cause analysis pipeline</p>
        </div>
        {result && (
          <Button
            variant="outline"
            size="sm"
            disabled={isReplaying}
            onClick={() => replay({ invId: result.investigation_id, mode: 'async' })}
            className="gap-2"
          >
            <RotateCcw className={cn('h-4 w-4', isReplaying && 'animate-spin')} />
            Replay
          </Button>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-[400px_1fr]">
        <div className="space-y-4">
          <StartInvestigationCard onResult={setResult} />

          {/* Confidence overview */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm flex items-center gap-2">
                <Cpu className="h-4 w-4 text-blue-400" />
                Phase Confidence
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {[
                { label: 'Log Analysis', value: result?.log_analysis?.confidence },
                { label: 'Metrics Analysis', value: result?.metrics_analysis?.confidence },
                { label: 'Root Cause', value: result?.root_cause_analysis?.confidence },
              ].map(({ label, value }) => (
                <div key={label}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-muted-foreground">{label}</span>
                    {value !== undefined && <span className="font-medium">{Math.round(value * 100)}%</span>}
                  </div>
                  <ConfidenceMeter value={value ?? 0} showLabel={false} />
                </div>
              ))}
              {!result && <p className="text-xs text-muted-foreground text-center py-2">Start an investigation to see confidence scores</p>}
            </CardContent>
          </Card>
        </div>

        <div>
          {result ? (
            <ResultPanel result={result} />
          ) : (
            <Card className="flex flex-col items-center justify-center py-16 text-center">
              <div className="rounded-full bg-muted p-4 mb-4">
                <Brain className="h-8 w-8 text-muted-foreground" />
              </div>
              <p className="font-medium">No investigation running</p>
              <p className="text-sm text-muted-foreground mt-1 max-w-xs">
                Fill in the form on the left and click "Start Investigation" to run the multi-agent pipeline, or load the demo.
              </p>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
