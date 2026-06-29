package com.incidentai.api.dto.request;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.List;

public record BatchMetricRequest(
        @NotNull @Size(min = 1, max = 5000) List<@Valid CreateMetricRequest> metrics
) {}
