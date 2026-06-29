package com.incidentai.api.dto.response;

import java.time.Instant;
import java.util.UUID;

public record MetricResponse(
        UUID id,
        String serviceName,
        String metricType,
        Double value,
        String unit,
        Instant timestamp
) {}
