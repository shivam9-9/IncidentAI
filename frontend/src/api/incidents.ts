import { apiRequest } from '@/lib/api-client';
import type { Incident, IncidentSeverity, IncidentStatus, PageResponse } from '@/types';

export interface CreateIncidentPayload {
  title: string;
  description?: string;
  severity: IncidentSeverity;
  status?: IncidentStatus;
}

export interface UpdateIncidentPayload {
  title?: string;
  description?: string;
  severity?: IncidentSeverity;
  status?: IncidentStatus;
}

export interface ListIncidentsParams {
  page?: number;
  size?: number;
  status?: IncidentStatus | '';
  severity?: IncidentSeverity | '';
}

export interface IncidentStats {
  total: number;
  open: number;
  investigating: number;
  critical: number;
  resolved: number;
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') q.set(k, String(v));
  });
  const s = q.toString();
  return s ? `?${s}` : '';
}

export const incidentsApi = {
  list: ({ page = 0, size = 20, status, severity }: ListIncidentsParams = {}) =>
    apiRequest<PageResponse<Incident>>(
      `/v1/incidents${buildQuery({ page, size, status: status || undefined, severity: severity || undefined })}`,
    ),

  getById: (id: string) => apiRequest<Incident>(`/v1/incidents/${id}`),

  create: (data: CreateIncidentPayload) =>
    apiRequest<Incident>('/v1/incidents', {
      method: 'POST',
      body: JSON.stringify({ ...data, status: data.status ?? 'OPEN' }),
    }),

  update: (id: string, data: UpdateIncidentPayload) =>
    apiRequest<Incident>(`/v1/incidents/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),

  delete: (id: string) => apiRequest<void>(`/v1/incidents/${id}`, { method: 'DELETE' }),

  getStats: () => apiRequest<IncidentStats>('/v1/incidents/stats'),
};
