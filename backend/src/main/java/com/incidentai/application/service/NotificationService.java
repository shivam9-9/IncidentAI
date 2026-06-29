package com.incidentai.application.service;

import com.incidentai.api.dto.request.NotificationRequest;

import java.util.UUID;

public interface NotificationService {

    /** Legacy method — kept for backward compat. */
    void send(NotificationRequest request);

    /** Simplified send — used internally. */
    void sendNotification(UUID userId, String message);
}
