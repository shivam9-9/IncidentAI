package com.incidentai.api.controller;

import com.incidentai.application.service.impl.NotificationServiceImpl;
import com.incidentai.domain.entity.Notification;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.data.domain.Page;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/v1/notifications")
@Tag(name = "Notifications", description = "Real-time and persisted in-app notifications")
public class NotificationController {

    private final NotificationServiceImpl notifService;

    public NotificationController(NotificationServiceImpl notifService) {
        this.notifService = notifService;
    }

    /** SSE stream — browser connects here for live notification push. */
    @GetMapping(value = "/stream/{userId}", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    @Operation(summary = "Subscribe to real-time notifications via SSE")
    public SseEmitter subscribe(@PathVariable UUID userId) {
        return notifService.subscribe(userId);
    }

    @GetMapping("/user/{userId}")
    @Operation(summary = "List paginated notifications for a user")
    public Page<Notification> list(
            @PathVariable UUID userId,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "20") int size) {
        return notifService.listForUser(userId, page, size);
    }

    @GetMapping("/user/{userId}/unread-count")
    public Map<String, Long> unreadCount(@PathVariable UUID userId) {
        return Map.of("unread", notifService.unreadCount(userId));
    }

    @PatchMapping("/{id}/read")
    @Operation(summary = "Mark a notification as read")
    public ResponseEntity<Void> markRead(@PathVariable UUID id,
                                          @RequestParam UUID userId) {
        notifService.markRead(id, userId);
        return ResponseEntity.noContent().build();
    }

    @PatchMapping("/user/{userId}/read-all")
    @Operation(summary = "Mark all notifications as read for a user")
    public Map<String, Integer> markAllRead(@PathVariable UUID userId) {
        int count = notifService.markAllRead(userId);
        return Map.of("marked", count);
    }

    @PostMapping("/broadcast")
    @Operation(summary = "Broadcast a notification to all users in the current tenant")
    public ResponseEntity<Void> broadcast(@RequestBody BroadcastRequest req) {
        notifService.broadcast(
                TenantContext.get(), req.type(), req.title(), req.message(), req.severity());
        return ResponseEntity.accepted().build();
    }

    public record BroadcastRequest(String type, String title, String message, String severity) {}
}
