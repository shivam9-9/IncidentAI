package com.incidentai.api.dto.response;

import java.time.Instant;
import java.util.UUID;

public record AgentFindingResponse(
        UUID id,
        UUID investigationId,
        String agentName,
        Double confidenceScore,
        String finding,
        Instant createdAt
) {}
