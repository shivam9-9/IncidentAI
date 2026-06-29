package com.incidentai.api.dto.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.PositiveOrZero;

import java.time.Instant;

public record CreateMetricRequest(
        @NotBlank String serviceName,
        @NotBlank String metricType,
        @NotNull @PositiveOrZero Double value,
        @NotNull Instant timestamp,
        String unit
) {}
