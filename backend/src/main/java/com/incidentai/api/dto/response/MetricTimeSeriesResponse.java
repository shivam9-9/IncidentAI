package com.incidentai.api.dto.response;

import java.util.List;

/** Time series payload for a single (serviceName, metricType) chart. */
public record MetricTimeSeriesResponse(
        String serviceName,
        String metricType,
        String unit,
        List<MetricTimePoint> points
) {}
