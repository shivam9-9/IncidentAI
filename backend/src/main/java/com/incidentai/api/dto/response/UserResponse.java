package com.incidentai.api.dto.response;

import com.incidentai.domain.enums.UserRole;

import java.time.Instant;
import java.util.UUID;

public record UserResponse(
        UUID id,
        String email,
        UserRole role,
        Instant createdAt
) {}
