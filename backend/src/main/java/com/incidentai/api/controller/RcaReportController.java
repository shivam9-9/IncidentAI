package com.incidentai.api.controller;

import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.api.dto.response.RcaReportResponse;
import com.incidentai.application.service.RcaReportService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/v1/reports")
@Tag(name = "RCA Reports", description = "Root cause analysis reports")
public class RcaReportController {

    private final RcaReportService rcaReportService;

    public RcaReportController(RcaReportService rcaReportService) {
        this.rcaReportService = rcaReportService;
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get RCA report by ID")
    public ResponseEntity<RcaReportResponse> getById(@PathVariable UUID id) {
        return ResponseEntity.ok(rcaReportService.getById(id));
    }

    @GetMapping("/investigation/{investigationId}")
    @Operation(summary = "Get RCA report by investigation ID")
    public ResponseEntity<RcaReportResponse> getByInvestigationId(@PathVariable UUID investigationId) {
        return ResponseEntity.ok(rcaReportService.getByInvestigationId(investigationId));
    }

    @GetMapping
    @Operation(summary = "List RCA reports")
    public ResponseEntity<PageResponse<RcaReportResponse>> list(
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "20") int size) {
        return ResponseEntity.ok(rcaReportService.list(page, size));
    }
}
