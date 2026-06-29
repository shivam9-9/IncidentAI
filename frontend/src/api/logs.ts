import { API_BASE_URL, ApiError } from '@/lib/api-client';
import { apiRequest } from '@/lib/api-client';
import type { LogEntry, LogLevel, LogFormat, PageResponse } from '@/types';

export interface LogSearchParams {
  page?: number;
  size?: number;
  serviceName?: string;
  level?: LogLevel | '';
  requestId?: string;
  traceId?: string;
  keyword?: string;
  start?: string;
  end?: string;
}

export interface LogUploadResult {
  serviceName: string;
  detectedFormat: string;
  totalLines: number;
  parsedCount: number;
  failedCount: number;
  parseErrors: string[];
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') q.set(k, String(v));
  });
  const s = q.toString();
  return s ? `?${s}` : '';
}

export const logsApi = {
  search: ({ page = 0, size = 50, serviceName, level, requestId, traceId, keyword, start, end }: LogSearchParams = {}) =>
    apiRequest<PageResponse<LogEntry>>(
      `/v1/logs${buildQuery({
        page,
        size,
        serviceName: serviceName || undefined,
        level: level || undefined,
        requestId: requestId || undefined,
        traceId: traceId || undefined,
        keyword: keyword || undefined,
        start: start || undefined,
        end: end || undefined,
      })}`,
    ),

  getById: (id: string) => apiRequest<LogEntry>(`/v1/logs/${id}`),

  ingest: (entry: {
    timestamp: string;
    serviceName: string;
    level: LogLevel;
    message: string;
    traceId?: string;
    requestId?: string;
  }) =>
    apiRequest<LogEntry>('/v1/logs', {
      method: 'POST',
      body: JSON.stringify(entry),
    }),

  getDistinctServices: () => apiRequest<string[]>('/v1/logs/services'),

  upload: async (
    file: File,
    serviceName: string,
    format: LogFormat = 'AUTO',
  ): Promise<LogUploadResult> => {
    const form = new FormData();
    form.append('file', file);
    form.append('serviceName', serviceName);
    form.append('format', format);

    const res = await fetch(`${API_BASE_URL}/v1/logs/upload`, {
      method: 'POST',
      body: form,
      // Note: do NOT set Content-Type; browser sets it with the multipart boundary
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({ message: res.statusText }));
      throw new ApiError(res.status, err.message ?? 'Upload failed');
    }
    return res.json() as Promise<LogUploadResult>;
  },
};
