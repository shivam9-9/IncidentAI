package com.incidentai.api.dto.response;

import java.time.Instant;

/**
 * Aggregated statistics for one (serviceName, metricType) combination
 * over a requested time window.
 */
public record MetricSummary(
        String serviceName,
        String metricType,
        String unit,
        Double current,       // latest sampled value
        Double min,
        Double max,
        Double avg,
        long   dataPoints,
        Instant lastUpdated,
        Double trendPercent   // (current - avg) / avg * 100; null when avg == 0
) {}
