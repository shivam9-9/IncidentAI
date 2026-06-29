package com.incidentai.application.service;

import com.incidentai.api.dto.request.BatchMetricRequest;
import com.incidentai.api.dto.request.CreateMetricRequest;
import com.incidentai.api.dto.response.*;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public interface MetricService {

    MetricResponse ingest(CreateMetricRequest request);

    BatchIngestResult ingestBatch(BatchMetricRequest request);

    PageResponse<MetricResponse> query(
            int page, int size,
            String serviceName, String metricType,
            Instant start, Instant end);

    MetricResponse getById(UUID id);

    List<MetricSummary> getSummary(String serviceName, Instant start, Instant end);

    MetricTimeSeriesResponse getTimeSeries(
            String serviceName, String metricType,
            Instant start, Instant end, int limit);

    List<String> getDistinctServiceNames();

    MetricSeedResult seedSampleData(String serviceName, int hoursBack, int intervalMinutes);
}
