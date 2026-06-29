package com.incidentai.api.dto.request;

import com.incidentai.domain.enums.LogLevel;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

import java.time.Instant;

public record CreateLogEntryRequest(
        @NotNull Instant timestamp,
        @NotBlank String serviceName,
        @NotNull LogLevel level,
        @NotBlank String message,
        String traceId,
        String requestId
) {}
