package com.incidentai.api.dto.response;

import com.incidentai.domain.enums.RecommendationPriority;

import java.util.UUID;

public record RecommendationResponse(
        UUID id,
        UUID investigationId,
        RecommendationPriority priority,
        String recommendation,
        Double confidenceScore
) {}
