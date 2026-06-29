import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { logsApi, type LogSearchParams, type LogUploadResult } from '@/api/logs';
import type { LogFormat } from '@/types';

export const logKeys = {
  all: ['logs'] as const,
  lists: () => [...logKeys.all, 'list'] as const,
  list: (params: LogSearchParams) => [...logKeys.lists(), params] as const,
  detail: (id: string) => [...logKeys.all, 'detail', id] as const,
  services: () => [...logKeys.all, 'services'] as const,
};

export function useLogsList(params: LogSearchParams = {}) {
  return useQuery({
    queryKey: logKeys.list(params),
    queryFn: () => logsApi.search(params),
    staleTime: 30_000,
    placeholderData: (prev) => prev,
  });
}

export function useLog(id: string) {
  return useQuery({
    queryKey: logKeys.detail(id),
    queryFn: () => logsApi.getById(id),
    enabled: Boolean(id),
  });
}

export function useDistinctLogServices() {
  return useQuery({
    queryKey: logKeys.services(),
    queryFn: logsApi.getDistinctServices,
    staleTime: 60_000,
  });
}

export function useUploadLogs() {
  const qc = useQueryClient();
  return useMutation<
    LogUploadResult,
    Error,
    { file: File; serviceName: string; format: LogFormat }
  >({
    mutationFn: ({ file, serviceName, format }) => logsApi.upload(file, serviceName, format),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: logKeys.lists() });
      qc.invalidateQueries({ queryKey: logKeys.services() });
    },
  });
}
