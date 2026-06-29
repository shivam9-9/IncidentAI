import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  startInvestigationV2, getInvestigationStatus, getInvestigationResult,
  submitApproval, getReasoningTraces, getConfidenceScores, getTimeline,
  getAuditLogs, listSnapshots, replayInvestigation,
} from '@/api/investigations';

// ── Investigations ────────────────────────────────────────────────────────────

export function useInvestigationStatus(id: string, enabled = true) {
  return useQuery({
    queryKey: ['investigation-status', id],
    queryFn:  () => getInvestigationStatus(id),
    enabled:  enabled && !!id,
    refetchInterval: (data) =>
      data.state.data?.status === 'RUNNING' ? 3000 : false,
  });
}

export function useInvestigationResult(id: string, enabled = true) {
  return useQuery({
    queryKey: ['investigation-result', id],
    queryFn:  () => getInvestigationResult(id),
    enabled:  enabled && !!id,
  });
}

export function useStartInvestigation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: startInvestigationV2,
    onSuccess: (data) => {
      qc.setQueryData(['investigation-result', data.investigation_id], data);
    },
  });
}

export function useSubmitApproval(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (decision: { decision: 'APPROVED' | 'REJECTED' | 'SKIPPED'; feedback?: string; reviewer?: string }) =>
      submitApproval(id, decision),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['investigation-status', id] });
      qc.invalidateQueries({ queryKey: ['investigation-result', id] });
    },
  });
}

// ── Reasoning ─────────────────────────────────────────────────────────────────

export function useReasoningTraces(invId: string, enabled = true) {
  return useQuery({
    queryKey: ['reasoning', invId],
    queryFn:  () => getReasoningTraces(invId),
    enabled:  enabled && !!invId,
  });
}

export function useConfidenceScores(invId: string, enabled = true) {
  return useQuery({
    queryKey: ['confidence', invId],
    queryFn:  () => getConfidenceScores(invId),
    enabled:  enabled && !!invId,
  });
}

// ── Timeline ──────────────────────────────────────────────────────────────────

export function useInvestigationTimeline(investigationId: string, enabled = true) {
  return useQuery({
    queryKey: ['timeline', investigationId],
    queryFn:  () => getTimeline(investigationId),
    enabled:  enabled && !!investigationId,
  });
}

// ── Audit ─────────────────────────────────────────────────────────────────────

export function useAuditLogs(params: { page?: number; size?: number; action?: string }) {
  return useQuery({
    queryKey: ['audit-logs', params],
    queryFn:  () => getAuditLogs(params),
  });
}

// ── Snapshots ─────────────────────────────────────────────────────────────────

export function useSnapshots() {
  return useQuery({
    queryKey: ['snapshots'],
    queryFn:  listSnapshots,
  });
}

export function useReplayInvestigation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ invId, mode }: { invId: string; mode?: 'sync' | 'async' }) =>
      replayInvestigation(invId, mode),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['snapshots'] });
    },
  });
}
