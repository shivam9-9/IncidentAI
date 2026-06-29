package com.incidentai.api.controller;

import com.incidentai.api.dto.request.CreateIncidentRequest;
import com.incidentai.api.dto.request.UpdateIncidentRequest;
import com.incidentai.api.dto.response.IncidentResponse;
import com.incidentai.api.dto.response.IncidentStatsResponse;
import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.application.service.IncidentService;
import com.incidentai.domain.enums.IncidentSeverity;
import com.incidentai.domain.enums.IncidentStatus;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/v1/incidents")
@Tag(name = "Incidents", description = "Production incident management")
public class IncidentController {

    private final IncidentService incidentService;

    public IncidentController(IncidentService incidentService) {
        this.incidentService = incidentService;
    }

    @PostMapping
    @Operation(summary = "Create a new incident")
    public ResponseEntity<IncidentResponse> create(@Valid @RequestBody CreateIncidentRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(incidentService.create(request));
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get incident by ID")
    public ResponseEntity<IncidentResponse> getById(@PathVariable UUID id) {
        return ResponseEntity.ok(incidentService.getById(id));
    }

    @GetMapping
    @Operation(summary = "List incidents with optional filters")
    public ResponseEntity<PageResponse<IncidentResponse>> list(
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "20") int size,
            @RequestParam(required = false) IncidentStatus status,
            @RequestParam(required = false) IncidentSeverity severity) {
        return ResponseEntity.ok(incidentService.list(page, size, status, severity));
    }

    @PutMapping("/{id}")
    @Operation(summary = "Update an incident")
    public ResponseEntity<IncidentResponse> update(
            @PathVariable UUID id, @Valid @RequestBody UpdateIncidentRequest request) {
        return ResponseEntity.ok(incidentService.update(id, request));
    }

    @DeleteMapping("/{id}")
    @Operation(summary = "Delete an incident")
    public ResponseEntity<Void> delete(@PathVariable UUID id) {
        incidentService.delete(id);
        return ResponseEntity.noContent().build();
    }

    @GetMapping("/stats")
    @Operation(summary = "Get incident statistics for the dashboard")
    public ResponseEntity<IncidentStatsResponse> getStats() {
        return ResponseEntity.ok(incidentService.getStats());
    }
}
