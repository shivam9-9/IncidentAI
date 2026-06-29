import { useQuery } from '@tanstack/react-query';

import { healthApi, incidentsApi, investigationsApi, logsApi, metricsApi, reportsApi } from '@/api';
import { useAuthStore } from '@/stores';

export const queryKeys = {
  health: ['health'] as const,
  incidents: (page: number) => ['incidents', page] as const,
  incident: (id: string) => ['incident', id] as const,
  logs: (page: number) => ['logs', page] as const,
  metrics: (page: number) => ['metrics', page] as const,
  investigations: (page: number) => ['investigations', page] as const,
  investigation: (id: string) => ['investigation', id] as const,
  reports: (page: number) => ['reports', page] as const,
};

export function useHealthCheck() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => healthApi.check(),
  });
}

export function useIncidents(page = 0) {
  const token = useAuthStore((s) => s.token);
  return useQuery({
    queryKey: queryKeys.incidents(page),
    queryFn: () => incidentsApi.list(token ?? '', page),
    enabled: false,
  });
}

export function useLogs(page = 0) {
  const token = useAuthStore((s) => s.token);
  return useQuery({
    queryKey: queryKeys.logs(page),
    queryFn: () => logsApi.search(token ?? '', page),
    enabled: false,
  });
}

export function useMetrics(page = 0) {
  const token = useAuthStore((s) => s.token);
  return useQuery({
    queryKey: queryKeys.metrics(page),
    queryFn: () => metricsApi.query(token ?? '', page),
    enabled: false,
  });
}

export function useInvestigations(page = 0) {
  const token = useAuthStore((s) => s.token);
  return useQuery({
    queryKey: queryKeys.investigations(page),
    queryFn: () => investigationsApi.list(token ?? '', page),
    enabled: false,
  });
}

export function useReports(page = 0) {
  const token = useAuthStore((s) => s.token);
  return useQuery({
    queryKey: queryKeys.reports(page),
    queryFn: () => reportsApi.list(token ?? '', page),
    enabled: false,
  });
}
