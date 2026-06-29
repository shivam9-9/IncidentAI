package com.incidentai.api.controller;

import com.incidentai.api.dto.request.CreateLogEntryRequest;
import com.incidentai.api.dto.response.LogEntryResponse;
import com.incidentai.api.dto.response.LogUploadResult;
import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.application.service.LogService;
import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/v1/logs")
@Tag(name = "Logs", description = "Log ingestion, parsing, and exploration")
public class LogController {

    private final LogService logService;

    public LogController(LogService logService) {
        this.logService = logService;
    }

    // ── single-entry ingest ───────────────────────────────────────────────────

    @PostMapping
    @Operation(summary = "Ingest a single structured log entry")
    public ResponseEntity<LogEntryResponse> ingest(@Valid @RequestBody CreateLogEntryRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(logService.ingest(request));
    }

    // ── file upload ───────────────────────────────────────────────────────────

    @PostMapping(value = "/upload", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @Operation(summary = "Upload a log file (JSON / Spring Boot / Nginx / plain) for batch parsing")
    public ResponseEntity<LogUploadResult> upload(
            @RequestParam("file") MultipartFile file,
            @RequestParam("serviceName") String serviceName,
            @RequestParam(value = "format", defaultValue = "AUTO") LogFormat format) {
        return ResponseEntity.ok(logService.upload(file, serviceName, format));
    }

    // ── search ────────────────────────────────────────────────────────────────

    @GetMapping
    @Operation(summary = "Search log entries with optional filters")
    public ResponseEntity<PageResponse<LogEntryResponse>> search(
            @RequestParam(defaultValue = "0")   int page,
            @RequestParam(defaultValue = "50")  int size,
            @RequestParam(required = false)     String serviceName,
            @RequestParam(required = false)     LogLevel level,
            @RequestParam(required = false)     String requestId,
            @RequestParam(required = false)     String traceId,
            @RequestParam(required = false)     String keyword,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant start,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant end) {
        return ResponseEntity.ok(
                logService.search(page, size, serviceName, level, requestId, traceId, keyword, start, end));
    }

    // ── by id ─────────────────────────────────────────────────────────────────

    @GetMapping("/{id}")
    @Operation(summary = "Get a single log entry by ID")
    public ResponseEntity<LogEntryResponse> getById(@PathVariable UUID id) {
        return ResponseEntity.ok(logService.getById(id));
    }

    // ── distinct services ─────────────────────────────────────────────────────

    @GetMapping("/services")
    @Operation(summary = "List all distinct service names present in stored logs")
    public ResponseEntity<List<String>> getDistinctServices() {
        return ResponseEntity.ok(logService.getDistinctServiceNames());
    }
}
