package com.incidentai.api.controller;

import com.incidentai.application.service.impl.TimelineServiceImpl;
import com.incidentai.domain.entity.TimelineEvent;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/v1/investigations/{investigationId}/timeline")
@Tag(name = "Investigation Timeline", description = "Chronological audit trail of investigation events")
public class TimelineController {

    private final TimelineServiceImpl timelineService;

    public TimelineController(TimelineServiceImpl timelineService) {
        this.timelineService = timelineService;
    }

    @GetMapping
    @Operation(summary = "Get full chronological timeline for an investigation")
    public List<TimelineEvent> getTimeline(@PathVariable UUID investigationId) {
        return timelineService.getTimeline(investigationId);
    }

    @GetMapping("/agents")
    @Operation(summary = "Get only agent-generated timeline events")
    public List<TimelineEvent> getAgentEvents(@PathVariable UUID investigationId) {
        return timelineService.getAgentEvents(investigationId);
    }

    @PostMapping
    @Operation(summary = "Manually append a timeline event (system/user note)")
    public ResponseEntity<TimelineEvent> addEvent(
            @PathVariable UUID investigationId,
            @RequestBody AddEventRequest req) {
        var event = timelineService.record(
                investigationId,
                req.eventType(),
                req.title(),
                req.description(),
                req.actor(),
                TimelineEvent.ActorType.USER,
                req.phase(),
                null,
                null);
        return ResponseEntity.ok(event);
    }

    public record AddEventRequest(
            String eventType,
            String title,
            String description,
            String actor,
            String phase
    ) {}
}
