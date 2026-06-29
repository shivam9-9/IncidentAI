package com.incidentai.api.dto.response;

public record MetricSeedResult(
        String serviceName,
        int hoursGenerated,
        int intervalMinutes,
        int pointsPerMetric,
        int totalPointsIngested
) {}
