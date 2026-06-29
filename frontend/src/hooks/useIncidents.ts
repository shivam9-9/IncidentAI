import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  type CreateIncidentPayload,
  type ListIncidentsParams,
  type UpdateIncidentPayload,
  incidentsApi,
} from '@/api/incidents';

export const incidentKeys = {
  all: ['incidents'] as const,
  lists: () => [...incidentKeys.all, 'list'] as const,
  list: (params: ListIncidentsParams) => [...incidentKeys.lists(), params] as const,
  details: () => [...incidentKeys.all, 'detail'] as const,
  detail: (id: string) => [...incidentKeys.details(), id] as const,
  stats: () => [...incidentKeys.all, 'stats'] as const,
};

export function useIncidentsList(params: ListIncidentsParams = {}) {
  return useQuery({
    queryKey: incidentKeys.list(params),
    queryFn: () => incidentsApi.list(params),
  });
}

export function useIncident(id: string) {
  return useQuery({
    queryKey: incidentKeys.detail(id),
    queryFn: () => incidentsApi.getById(id),
    enabled: Boolean(id),
  });
}

/** Alias for use in IncidentDetailPage */
export const useIncidentDetail = useIncident;

export function useIncidentStats() {
  return useQuery({
    queryKey: incidentKeys.stats(),
    queryFn: incidentsApi.getStats,
    staleTime: 60_000,
  });
}

export function useCreateIncident() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateIncidentPayload) => incidentsApi.create(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: incidentKeys.lists() });
      qc.invalidateQueries({ queryKey: incidentKeys.stats() });
    },
  });
}

export function useUpdateIncident(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: UpdateIncidentPayload) => incidentsApi.update(id, data),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: incidentKeys.lists() });
      qc.invalidateQueries({ queryKey: incidentKeys.stats() });
      qc.setQueryData(incidentKeys.detail(id), updated);
    },
  });
}

export function useDeleteIncident() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => incidentsApi.delete(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: incidentKeys.lists() });
      qc.invalidateQueries({ queryKey: incidentKeys.stats() });
    },
  });
}
