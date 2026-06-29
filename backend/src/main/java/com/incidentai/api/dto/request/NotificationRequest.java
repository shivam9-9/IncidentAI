package com.incidentai.api.dto.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

public record NotificationRequest(
        @NotBlank String channel,
        @NotBlank String recipient,
        @NotBlank String subject,
        @NotBlank String message,
        @NotNull String severity
) {}
