package com.incidentai.api.controller;

import com.incidentai.api.dto.request.BatchMetricRequest;
import com.incidentai.api.dto.request.CreateMetricRequest;
import com.incidentai.api.dto.response.*;
import com.incidentai.application.service.MetricService;
import com.incidentai.domain.enums.MetricType;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/v1/metrics")
@Tag(name = "Metrics", description = "Metrics ingestion, querying, and dashboard data")
public class MetricController {

    private final MetricService metricService;

    public MetricController(MetricService metricService) {
        this.metricService = metricService;
    }

    // ── ingest ────────────────────────────────────────────────────────────────

    @PostMapping
    @Operation(summary = "Ingest a single metric data point")
    public ResponseEntity<MetricResponse> ingest(@Valid @RequestBody CreateMetricRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(metricService.ingest(request));
    }

    @PostMapping("/batch")
    @Operation(summary = "Batch ingest up to 5,000 metric data points")
    public ResponseEntity<BatchIngestResult> ingestBatch(@Valid @RequestBody BatchMetricRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(metricService.ingestBatch(request));
    }

    // ── query ─────────────────────────────────────────────────────────────────

    @GetMapping
    @Operation(summary = "Paginated query with optional filters")
    public ResponseEntity<PageResponse<MetricResponse>> query(
            @RequestParam(defaultValue = "0")  int page,
            @RequestParam(defaultValue = "50") int size,
            @RequestParam(required = false)    String serviceName,
            @RequestParam(required = false)    String metricType,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant start,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant end) {
        return ResponseEntity.ok(metricService.query(page, size, serviceName, metricType, start, end));
    }

    @GetMapping("/{id}")
    @Operation(summary = "Get a single metric point by ID")
    public ResponseEntity<MetricResponse> getById(@PathVariable UUID id) {
        return ResponseEntity.ok(metricService.getById(id));
    }

    // ── analytics ─────────────────────────────────────────────────────────────

    @GetMapping("/summary")
    @Operation(summary = "Aggregated stats (min/max/avg/current) per service + metric type")
    public ResponseEntity<List<MetricSummary>> getSummary(
            @RequestParam(required = false) String serviceName,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant start,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant end) {
        Instant resolvedEnd   = end   != null ? end   : Instant.now();
        Instant resolvedStart = start != null ? start : resolvedEnd.minus(24, ChronoUnit.HOURS);
        return ResponseEntity.ok(metricService.getSummary(serviceName, resolvedStart, resolvedEnd));
    }

    @GetMapping("/timeseries")
    @Operation(summary = "Time-ordered data points for a single (service, metricType) chart")
    public ResponseEntity<MetricTimeSeriesResponse> getTimeSeries(
            @RequestParam                   String  serviceName,
            @RequestParam                   String  metricType,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant start,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant end,
            @RequestParam(defaultValue = "1500") @Min(1) @Max(5000) int limit) {
        Instant resolvedEnd   = end   != null ? end   : Instant.now();
        Instant resolvedStart = start != null ? start : resolvedEnd.minus(24, ChronoUnit.HOURS);
        return ResponseEntity.ok(
                metricService.getTimeSeries(serviceName, metricType, resolvedStart, resolvedEnd, limit));
    }

    // ── meta ──────────────────────────────────────────────────────────────────

    @GetMapping("/services")
    @Operation(summary = "List all service names that have reported metrics")
    public ResponseEntity<List<String>> getDistinctServices() {
        return ResponseEntity.ok(metricService.getDistinctServiceNames());
    }

    @GetMapping("/types")
    @Operation(summary = "List all supported metric types with their units")
    public ResponseEntity<List<MetricTypeInfo>> getMetricTypes() {
        List<MetricTypeInfo> types = Arrays.stream(MetricType.values())
                .map(t -> new MetricTypeInfo(t.name(), t.getLabel(), t.getUnit(), t.getDescription()))
                .toList();
        return ResponseEntity.ok(types);
    }

    // ── seed ─────────────────────────────────────────────────────────────────

    @PostMapping("/seed")
    @Operation(summary = "Generate realistic sample data for a service (demo / dev only)")
    public ResponseEntity<MetricSeedResult> seed(
            @RequestParam                          String  serviceName,
            @RequestParam(defaultValue = "24")     @Min(1) @Max(720) int hoursBack,
            @RequestParam(defaultValue = "1")      @Min(1) @Max(60)  int intervalMinutes) {
        return ResponseEntity.ok(metricService.seedSampleData(serviceName, hoursBack, intervalMinutes));
    }

    // ── inner DTO ─────────────────────────────────────────────────────────────

    public record MetricTypeInfo(String type, String label, String unit, String description) {}
}
