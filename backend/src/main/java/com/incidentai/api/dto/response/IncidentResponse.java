package com.incidentai.api.dto.response;

import com.incidentai.domain.enums.IncidentSeverity;
import com.incidentai.domain.enums.IncidentStatus;

import java.time.Instant;
import java.util.UUID;

public record IncidentResponse(
        UUID id,
        String title,
        String description,
        IncidentSeverity severity,
        IncidentStatus status,
        Instant createdAt,
        Instant updatedAt
) {}
