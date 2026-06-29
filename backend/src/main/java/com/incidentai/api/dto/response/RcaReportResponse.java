package com.incidentai.api.dto.response;

import java.time.Instant;
import java.util.UUID;

public record RcaReportResponse(
        UUID id,
        UUID investigationId,
        String summary,
        String rootCause,
        String impact,
        String recommendations,
        Instant generatedAt
) {}
