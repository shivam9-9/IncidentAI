package com.incidentai.api.dto.request;

import jakarta.validation.constraints.NotNull;

import java.util.UUID;

public record StartInvestigationRequest(
        @NotNull UUID incidentId
) {}
