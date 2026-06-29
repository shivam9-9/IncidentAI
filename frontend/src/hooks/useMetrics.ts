import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  metricsApi,
  type MetricQueryParams,
  type SummaryParams,
  type TimeSeriesParams,
} from '@/api/metrics';
import type { MetricType } from '@/types';

export const METRIC_TYPES: MetricType[] = [
  'CPU_USAGE',
  'MEMORY_USAGE',
  'RESPONSE_TIME',
  'ERROR_RATE',
  'THROUGHPUT',
];

export const metricKeys = {
  all:         ['metrics'] as const,
  lists:       () => [...metricKeys.all, 'list'] as const,
  list:        (p: MetricQueryParams) => [...metricKeys.lists(), p] as const,
  detail:      (id: string) => [...metricKeys.all, 'detail', id] as const,
  services:    () => [...metricKeys.all, 'services'] as const,
  types:       () => [...metricKeys.all, 'types'] as const,
  summaries:   () => [...metricKeys.all, 'summary'] as const,
  summary:     (p: SummaryParams) => [...metricKeys.summaries(), p] as const,
  seriesAll:   () => [...metricKeys.all, 'timeseries'] as const,
  series:      (p: TimeSeriesParams) => [...metricKeys.seriesAll(), p] as const,
};

// ── queries ────────────────────────────────────────────────────────────────

export function useMetricsList(params: MetricQueryParams = {}) {
  return useQuery({
    queryKey: metricKeys.list(params),
    queryFn:  () => metricsApi.query(params),
    staleTime: 30_000,
    placeholderData: (prev) => prev,
  });
}

export function useDistinctMetricServices() {
  return useQuery({
    queryKey: metricKeys.services(),
    queryFn:  metricsApi.getDistinctServices,
    staleTime: 60_000,
  });
}

export function useMetricTypes() {
  return useQuery({
    queryKey: metricKeys.types(),
    queryFn:  metricsApi.getMetricTypes,
    staleTime: Infinity,
  });
}

export function useMetricSummary(params: SummaryParams) {
  return useQuery({
    queryKey: metricKeys.summary(params),
    queryFn:  () => metricsApi.getSummary(params),
    staleTime: 30_000,
    enabled: !!(params.serviceName),
  });
}

/**
 * Fires one time-series query per metric type in parallel.
 * Returns an array matching METRIC_TYPES order.
 */
export function useAllTimeSeries(serviceName: string, start: string, end: string) {
  return useQueries({
    queries: METRIC_TYPES.map((type) => ({
      queryKey: metricKeys.series({ serviceName, metricType: type, start, end }),
      queryFn:  () => metricsApi.getTimeSeries({ serviceName, metricType: type, start, end }),
      enabled:  !!serviceName,
      staleTime: 30_000,
    })),
  });
}

// ── mutations ──────────────────────────────────────────────────────────────

export function useSeedMetrics() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      serviceName,
      hoursBack,
      intervalMinutes,
    }: {
      serviceName: string;
      hoursBack: number;
      intervalMinutes: number;
    }) => metricsApi.seed(serviceName, hoursBack, intervalMinutes),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: metricKeys.all });
    },
  });
}

export function useIngestMetric() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: metricsApi.ingest,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: metricKeys.seriesAll() });
      qc.invalidateQueries({ queryKey: metricKeys.summaries() });
    },
  });
}
