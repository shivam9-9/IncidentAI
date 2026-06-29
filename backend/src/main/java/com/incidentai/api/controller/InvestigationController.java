package com.incidentai.api.controller;

import com.incidentai.api.dto.request.StartInvestigationRequest;
import com.incidentai.api.dto.response.*;
import com.incidentai.application.service.InvestigationService;
import com.incidentai.domain.enums.InvestigationStatus;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/v1/investigations")
@Tag(name = "Investigations", description = "AI-powered incident investigations")
public class InvestigationController {

    private final InvestigationService investigationService;

    public InvestigationController(InvestigationService investigationService) {
        this.investigationService = investigationService;
    }

    @PostMapping
    @Operation(summary = "Start a new investigation for an incident")
    public ResponseEntity<InvestigationResponse> start(@Valid @RequestBody StartInvestigationRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(investigationService.start(request));
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get investigation by ID")
    public ResponseEntity<InvestigationResponse> getById(@PathVariable UUID id) {
        return ResponseEntity.ok(investigationService.getById(id));
    }

    @GetMapping
    @Operation(summary = "List investigations")
    public ResponseEntity<PageResponse<InvestigationResponse>> list(
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "20") int size,
            @RequestParam(required = false) InvestigationStatus status) {
        return ResponseEntity.ok(investigationService.list(page, size, status));
    }

    @GetMapping("/incident/{incidentId}")
    @Operation(summary = "List investigations for an incident")
    public ResponseEntity<List<InvestigationResponse>> listByIncident(@PathVariable UUID incidentId) {
        return ResponseEntity.ok(investigationService.listByIncident(incidentId));
    }

    @PostMapping("/{id}/cancel")
    @Operation(summary = "Cancel a running investigation")
    public ResponseEntity<InvestigationResponse> cancel(@PathVariable UUID id) {
        return ResponseEntity.ok(investigationService.cancel(id));
    }

    @GetMapping("/{id}/findings")
    @Operation(summary = "Get agent findings for an investigation")
    public ResponseEntity<List<AgentFindingResponse>> getFindings(@PathVariable UUID id) {
        return ResponseEntity.ok(investigationService.getFindings(id));
    }

    @GetMapping("/{id}/recommendations")
    @Operation(summary = "Get recommendations for an investigation")
    public ResponseEntity<List<RecommendationResponse>> getRecommendations(@PathVariable UUID id) {
        return ResponseEntity.ok(investigationService.getRecommendations(id));
    }
}
