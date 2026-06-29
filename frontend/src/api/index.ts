import { apiRequest } from '@/lib/api-client';
import type {
  AuthResponse,
  Incident,
  Investigation,
  LogEntry,
  Metric,
  PageResponse,
  RcaReport,
  User,
} from '@/types';

export const authApi = {
  login: (email: string, password: string) =>
    apiRequest<AuthResponse>('/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (email: string, password: string, role: string) =>
    apiRequest<AuthResponse>('/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, role }),
    }),
  me: (email: string, token: string) =>
    apiRequest<User>(`/v1/auth/me?email=${encodeURIComponent(email)}`, { token }),
};

export const incidentsApi = {
  list: (token: string, page = 0, size = 20) =>
    apiRequest<PageResponse<Incident>>(`/v1/incidents?page=${page}&size=${size}`, { token }),
  getById: (token: string, id: string) =>
    apiRequest<Incident>(`/v1/incidents/${id}`, { token }),
};

export const logsApi = {
  search: (token: string, page = 0, size = 50) =>
    apiRequest<PageResponse<LogEntry>>(`/v1/logs?page=${page}&size=${size}`, { token }),
};

export const metricsApi = {
  query: (token: string, page = 0, size = 50) =>
    apiRequest<PageResponse<Metric>>(`/v1/metrics?page=${page}&size=${size}`, { token }),
};

export const investigationsApi = {
  list: (token: string, page = 0, size = 20) =>
    apiRequest<PageResponse<Investigation>>(`/v1/investigations?page=${page}&size=${size}`, {
      token,
    }),
  getById: (token: string, id: string) =>
    apiRequest<Investigation>(`/v1/investigations/${id}`, { token }),
};

export const reportsApi = {
  list: (token: string, page = 0, size = 20) =>
    apiRequest<PageResponse<RcaReport>>(`/v1/reports?page=${page}&size=${size}`, { token }),
  getById: (token: string, id: string) =>
    apiRequest<RcaReport>(`/v1/reports/${id}`, { token }),
};

export const healthApi = {
  check: () => apiRequest<{ status: string; service: string }>('/v1/health'),
};
