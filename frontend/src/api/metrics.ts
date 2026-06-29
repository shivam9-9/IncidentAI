import { apiRequest } from '@/lib/api-client';
import type {
  Metric,
  MetricSeedResult,
  MetricSummary,
  MetricTimeSeriesResponse,
  MetricTypeInfo,
  PageResponse,
} from '@/types';

// ── request types ──────────────────────────────────────────────────────────

export interface IngestMetricPayload {
  serviceName: string;
  metricType: string;
  value: number;
  timestamp: string;
  unit?: string;
}

export interface BatchIngestPayload {
  metrics: IngestMetricPayload[];
}

export interface MetricQueryParams {
  page?: number;
  size?: number;
  serviceName?: string;
  metricType?: string;
  start?: string;
  end?: string;
}

export interface TimeSeriesParams {
  serviceName: string;
  metricType: string;
  start?: string;
  end?: string;
  limit?: number;
}

export interface SummaryParams {
  serviceName?: string;
  start?: string;
  end?: string;
}

// Not re-exported from types to keep this file self-contained
interface BatchIngestResultLocal {
  total: number;
  ingested: number;
}

// ── helpers ────────────────────────────────────────────────────────────────

function buildQuery(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') q.set(k, String(v));
  });
  const s = q.toString();
  return s ? `?${s}` : '';
}

// ── API client ─────────────────────────────────────────────────────────────

export const metricsApi = {
  ingest: (data: IngestMetricPayload) =>
    apiRequest<Metric>('/v1/metrics', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  ingestBatch: (data: BatchIngestPayload) =>
    apiRequest<BatchIngestResultLocal>('/v1/metrics/batch', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  query: (params: MetricQueryParams = {}) =>
    apiRequest<PageResponse<Metric>>(
      `/v1/metrics${buildQuery({
        page:        params.page,
        size:        params.size,
        serviceName: params.serviceName || undefined,
        metricType:  params.metricType  || undefined,
        start:       params.start       || undefined,
        end:         params.end         || undefined,
      })}`,
    ),

  getById: (id: string) => apiRequest<Metric>(`/v1/metrics/${id}`),

  getSummary: (params: SummaryParams = {}) =>
    apiRequest<MetricSummary[]>(
      `/v1/metrics/summary${buildQuery({
        serviceName: params.serviceName || undefined,
        start:       params.start       || undefined,
        end:         params.end         || undefined,
      })}`,
    ),

  getTimeSeries: (params: TimeSeriesParams) =>
    apiRequest<MetricTimeSeriesResponse>(
      `/v1/metrics/timeseries${buildQuery({
        serviceName: params.serviceName,
        metricType:  params.metricType,
        start:       params.start  || undefined,
        end:         params.end    || undefined,
        limit:       params.limit  || 1500,
      })}`,
    ),

  getDistinctServices: () => apiRequest<string[]>('/v1/metrics/services'),

  getMetricTypes: () => apiRequest<MetricTypeInfo[]>('/v1/metrics/types'),

  seed: (serviceName: string, hoursBack = 24, intervalMinutes = 1) =>
    apiRequest<MetricSeedResult>(
      `/v1/metrics/seed${buildQuery({ serviceName, hoursBack, intervalMinutes })}`,
      { method: 'POST' },
    ),
};

// Re-export for hooks
export type { MetricSeedResult };
