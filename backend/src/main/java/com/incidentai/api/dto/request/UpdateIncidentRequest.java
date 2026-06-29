package com.incidentai.api.dto.request;

import com.incidentai.domain.enums.IncidentSeverity;
import com.incidentai.domain.enums.IncidentStatus;
import jakarta.validation.constraints.Size;

public record UpdateIncidentRequest(
        @Size(max = 500, message = "Title must not exceed 500 characters")
        String title,

        @Size(max = 5000, message = "Description must not exceed 5000 characters")
        String description,

        IncidentSeverity severity,

        IncidentStatus status
) {}
