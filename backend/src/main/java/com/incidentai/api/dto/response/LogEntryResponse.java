package com.incidentai.api.dto.response;

import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;

import java.time.Instant;
import java.util.UUID;

public record LogEntryResponse(
        UUID id,
        Instant timestamp,
        String serviceName,
        LogLevel level,
        String message,
        String traceId,
        String requestId,
        LogFormat format,
        String rawLine,
        String sourceIp,
        String httpMethod,
        String httpPath,
        Integer httpStatus,
        Long responseTimeMs
) {}
