package com.incidentai.application.service.impl;

import com.incidentai.api.dto.request.CreateLogEntryRequest;
import com.incidentai.api.dto.response.LogEntryResponse;
import com.incidentai.api.dto.response.LogUploadResult;
import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.api.exception.ResourceNotFoundException;
import com.incidentai.api.mapper.EntityMapper;
import com.incidentai.application.service.LogService;
import com.incidentai.domain.entity.LogEntry;
import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import com.incidentai.domain.repository.LogEntryRepository;
import com.incidentai.infrastructure.parser.LogParserService;
import com.incidentai.infrastructure.parser.ParsedLogEntry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

@Service
@Transactional
public class LogServiceImpl implements LogService {

    private static final Logger log = LoggerFactory.getLogger(LogServiceImpl.class);
    private static final int BATCH_SIZE  = 500;
    private static final int MAX_ERRORS  = 50;

    private final LogEntryRepository repository;
    private final LogParserService   parserService;
    private final EntityMapper       mapper;

    public LogServiceImpl(LogEntryRepository repository,
                          LogParserService parserService,
                          EntityMapper mapper) {
        this.repository    = repository;
        this.parserService = parserService;
        this.mapper        = mapper;
    }

    // ── single entry ingest ───────────────────────────────────────────────────

    @Override
    public LogEntryResponse ingest(CreateLogEntryRequest request) {
        LogEntry entry = new LogEntry();
        entry.setTimestamp(request.timestamp());
        entry.setServiceName(request.serviceName());
        entry.setLevel(request.level());
        entry.setMessage(request.message());
        entry.setTraceId(request.traceId());
        entry.setRequestId(request.requestId());
        entry.setFormat(LogFormat.PLAIN);
        return mapper.toLogEntryResponse(repository.save(entry));
    }

    // ── search ────────────────────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public PageResponse<LogEntryResponse> search(int page, int size, String serviceName,
                                                  LogLevel level, String requestId, String traceId,
                                                  String keyword, Instant start, Instant end) {
        var pageable = PageRequest.of(page, Math.min(size, 200),
                Sort.by("timestamp").descending());
        var result = repository.search(
                nullIfBlank(serviceName), level,
                nullIfBlank(requestId),   nullIfBlank(traceId),
                start, end,               nullIfBlank(keyword),
                pageable);
        return mapper.toPageResponse(result, mapper::toLogEntryResponse);
    }

    // ── get by id ─────────────────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public LogEntryResponse getById(UUID id) {
        return repository.findById(id)
                .map(mapper::toLogEntryResponse)
                .orElseThrow(() -> new ResourceNotFoundException("Log entry not found: " + id));
    }

    // ── file upload ───────────────────────────────────────────────────────────

    @Override
    public LogUploadResult upload(MultipartFile file, String serviceName, LogFormat format) {
        if (file == null || file.isEmpty()) {
            return new LogUploadResult(serviceName, format.name(), 0, 0, 0, List.of("Empty file"));
        }

        int totalLines  = 0;
        int parsedCount = 0;
        int failedCount = 0;
        String detectedFormat = format == LogFormat.AUTO ? "AUTO" : format.name();
        List<String> parseErrors = new ArrayList<>();
        List<LogEntry> batch = new ArrayList<>();

        try (BufferedReader reader = new BufferedReader(
                new InputStreamReader(file.getInputStream(), StandardCharsets.UTF_8))) {
            String rawLine;
            while ((rawLine = reader.readLine()) != null) {
                if (rawLine.isBlank()) continue;
                totalLines++;

                Optional<ParsedLogEntry> parsed = parserService.parse(rawLine, serviceName, format);
                if (parsed.isEmpty()) {
                    failedCount++;
                    if (parseErrors.size() < MAX_ERRORS) {
                        parseErrors.add("Line " + totalLines + ": " + truncate(rawLine, 120));
                    }
                    continue;
                }

                ParsedLogEntry p = parsed.get();
                if (detectedFormat.equals("AUTO") && parsedCount == 0) {
                    detectedFormat = p.getFormat().name();
                }

                batch.add(toEntity(p, serviceName));
                parsedCount++;

                if (batch.size() >= BATCH_SIZE) {
                    repository.saveAll(batch);
                    batch.clear();
                }
            }
            if (!batch.isEmpty()) repository.saveAll(batch);
        } catch (Exception e) {
            log.error("Failed to process log file upload for service '{}'", serviceName, e);
            parseErrors.add("File read error: " + e.getMessage());
        }

        return new LogUploadResult(serviceName, detectedFormat, totalLines,
                parsedCount, failedCount, parseErrors);
    }

    // ── distinct service names ────────────────────────────────────────────────

    @Override
    @Transactional(readOnly = true)
    public List<String> getDistinctServiceNames() {
        return repository.findDistinctServiceNames();
    }

    // ── helpers ───────────────────────────────────────────────────────────────

    private LogEntry toEntity(ParsedLogEntry p, String fallbackService) {
        LogEntry e = new LogEntry();
        e.setTimestamp(p.getTimestamp() != null ? p.getTimestamp() : Instant.now());
        e.setServiceName(p.getServiceName() != null ? p.getServiceName() : fallbackService);
        e.setLevel(p.getLevel() != null ? p.getLevel() : LogLevel.INFO);
        e.setMessage(p.getMessage() != null ? p.getMessage() : "");
        e.setTraceId(p.getTraceId());
        e.setRequestId(p.getRequestId());
        e.setRawLine(p.getRawLine());
        e.setFormat(p.getFormat() != null ? p.getFormat() : LogFormat.PLAIN);
        e.setSourceIp(p.getSourceIp());
        e.setHttpMethod(p.getHttpMethod());
        e.setHttpPath(p.getHttpPath());
        e.setHttpStatus(p.getHttpStatus());
        e.setResponseTimeMs(p.getResponseTimeMs());
        return e;
    }

    private static String nullIfBlank(String s) {
        return (s == null || s.isBlank()) ? null : s;
    }

    private static String truncate(String s, int max) {
        return s.length() > max ? s.substring(0, max) + "…" : s;
    }
}
