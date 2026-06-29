import { apiClient } from '@/lib/api-client';
import type {
  InvestigationResult, AgentReasoningTrace,
  TimelineEvent, AuditLog, PageResponse,
} from '@/types';

const AGENT_BASE = '/api/v2'; // proxied to agent-service via vite

// ── Investigation lifecycle ───────────────────────────────────────────────────

export async function startInvestigationV2(payload: {
  investigation_id?: string;
  incident_id?: string;
  incident_title: string;
  incident_description?: string;
  severity: string;
  service_name: string;
  raw_logs?: unknown[];
  raw_metrics?: unknown[];
  require_human_approval?: boolean;
}) {
  const r = await fetch(`${AGENT_BASE}/investigations/execute`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`Failed to start investigation: ${r.status}`);
  return r.json() as Promise<InvestigationResult>;
}

export async function getInvestigationStatus(id: string): Promise<{ status: string; phase?: string; review_data?: unknown }> {
  const r = await fetch(`${AGENT_BASE}/investigations/${id}/status`);
  if (!r.ok) throw new Error(`Status check failed: ${r.status}`);
  return r.json();
}

export async function getInvestigationResult(id: string): Promise<InvestigationResult> {
  const r = await fetch(`${AGENT_BASE}/investigations/${id}/result`);
  if (!r.ok) throw new Error(`Result fetch failed: ${r.status}`);
  return r.json();
}

export async function submitApproval(id: string, decision: {
  decision: 'APPROVED' | 'REJECTED' | 'SKIPPED';
  feedback?: string;
  reviewer?: string;
}) {
  const r = await fetch(`${AGENT_BASE}/investigations/${id}/approve`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(decision),
  });
  if (!r.ok) throw new Error(`Approval failed: ${r.status}`);
  return r.json();
}

// ── Reasoning viewer ──────────────────────────────────────────────────────────

export async function getReasoningTraces(invId: string): Promise<{
  investigation_id: string;
  agent_count: number;
  agents: Record<string, AgentReasoningTrace>;
}> {
  const r = await fetch(`${AGENT_BASE}/reasoning/${invId}`);
  if (!r.ok) throw new Error(`Reasoning fetch failed: ${r.status}`);
  return r.json();
}

export async function getConfidenceScores(invId: string): Promise<{
  investigation_id: string;
  overall_confidence?: number;
  phase_scores: Record<string, number>;
  agent_scores: Record<string, number>;
  interpretation: string;
}> {
  const r = await fetch(`${AGENT_BASE}/confidence/${invId}`);
  if (!r.ok) throw new Error(`Confidence fetch failed: ${r.status}`);
  return r.json();
}

// ── Snapshots ─────────────────────────────────────────────────────────────────

export async function listSnapshots() {
  const r = await fetch(`${AGENT_BASE}/snapshots`);
  if (!r.ok) throw new Error(`Snapshots fetch failed: ${r.status}`);
  return r.json();
}

export async function replayInvestigation(invId: string, mode: 'sync' | 'async' = 'async') {
  const r = await fetch(`${AGENT_BASE}/replay`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ investigation_id: invId, mode }),
  });
  if (!r.ok) throw new Error(`Replay failed: ${r.status}`);
  return r.json();
}

// ── Backend timeline ──────────────────────────────────────────────────────────

export async function getTimeline(investigationId: string): Promise<TimelineEvent[]> {
  const r = await apiClient.get<TimelineEvent[]>(`/v1/investigations/${investigationId}/timeline`);
  return r;
}

// ── Audit logs ────────────────────────────────────────────────────────────────

export async function getAuditLogs(params: {
  page?: number;
  size?: number;
  action?: string;
}) {
  const p = new URLSearchParams();
  if (params.page !== undefined) p.set('page', String(params.page));
  if (params.size !== undefined) p.set('size', String(params.size));
  if (params.action) p.set('action', params.action);
  return apiClient.get<PageResponse<AuditLog>>(`/v1/audit-logs?${p}`);
}
