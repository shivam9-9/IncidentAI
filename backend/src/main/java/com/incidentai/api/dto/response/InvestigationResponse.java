package com.incidentai.api.dto.response;

import com.incidentai.domain.enums.InvestigationStatus;

import java.time.Instant;
import java.util.UUID;

public record InvestigationResponse(
        UUID id,
        UUID incidentId,
        InvestigationStatus status,
        Instant startedAt,
        Instant completedAt
) {}
