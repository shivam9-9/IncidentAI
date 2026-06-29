package com.incidentai.infrastructure.parser;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.Optional;

/**
 * Parses structured JSON log lines.
 *
 * Handles multiple common JSON log schemas:
 *  - Generic: { "level", "message", "timestamp", "service", "traceId", "requestId" }
 *  - Spring Boot JSON (Logstash/ECS): { "@timestamp", "log.level", "message", "service.name" }
 *  - Winston/Bunyan: { "level", "msg", "time", "name" }
 */
@Component
public class JsonLogParser implements LogParser {

    private final ObjectMapper objectMapper;

    public JsonLogParser(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    @Override
    public LogFormat getFormat() {
        return LogFormat.JSON;
    }

    @Override
    public boolean canParse(String rawLine) {
        String trimmed = rawLine == null ? "" : rawLine.trim();
        return trimmed.startsWith("{") && trimmed.endsWith("}");
    }

    @Override
    public Optional<ParsedLogEntry> parse(String rawLine, String defaultServiceName) {
        try {
            JsonNode root = objectMapper.readTree(rawLine);
            ParsedLogEntry entry = new ParsedLogEntry();
            entry.setRawLine(rawLine);
            entry.setFormat(LogFormat.JSON);

            entry.setTimestamp(extractTimestamp(root));
            entry.setLevel(extractLevel(root));
            entry.setMessage(extractMessage(root));
            entry.setServiceName(extractString(root, defaultServiceName,
                    "service", "service.name", "application", "app", "logger_name"));
            entry.setTraceId(extractString(root, null,
                    "traceId", "trace_id", "trace.id", "X-B3-TraceId"));
            entry.setRequestId(extractString(root, null,
                    "requestId", "request_id", "X-Request-ID", "correlationId"));

            if (entry.getMessage() == null) return Optional.empty();
            return Optional.of(entry);
        } catch (Exception e) {
            return Optional.empty();
        }
    }

    private Instant extractTimestamp(JsonNode root) {
        for (String field : new String[]{"timestamp", "@timestamp", "time", "date", "ts", "dateTime"}) {
            JsonNode node = root.get(field);
            if (node != null && node.isTextual()) {
                try {
                    return Instant.parse(normaliseTimestamp(node.asText()));
                } catch (DateTimeParseException ignored) { /* try next */ }
            }
        }
        return Instant.now();
    }

    private String normaliseTimestamp(String ts) {
        // "2024-01-15 10:30:00.123" → "2024-01-15T10:30:00.123Z"
        if (ts.contains(" ") && !ts.contains("T")) {
            ts = ts.replace(" ", "T");
        }
        if (!ts.endsWith("Z") && !ts.contains("+") && !ts.matches(".*[+-]\\d{2}:?\\d{2}$")) {
            ts = ts + "Z";
        }
        return ts;
    }

    private LogLevel extractLevel(JsonNode root) {
        String raw = null;
        for (String field : new String[]{"level", "severity", "log.level", "logLevel", "log_level", "lvl"}) {
            JsonNode node = root.get(field);
            if (node != null && node.isTextual()) { raw = node.asText().toUpperCase(); break; }
            // handle numeric bunyan levels
            if (node != null && node.isNumber()) {
                return bunyanToLevel(node.asInt());
            }
        }
        if (raw == null) return LogLevel.INFO;
        return switch (raw) {
            case "FATAL", "CRITICAL", "EMERGENCY" -> LogLevel.FATAL;
            case "ERROR", "ERR"                   -> LogLevel.ERROR;
            case "WARN", "WARNING"                -> LogLevel.WARN;
            case "DEBUG", "DBG"                   -> LogLevel.DEBUG;
            case "TRACE", "VERBOSE"               -> LogLevel.TRACE;
            default                               -> LogLevel.INFO;
        };
    }

    private LogLevel bunyanToLevel(int n) {
        if (n >= 60) return LogLevel.FATAL;
        if (n >= 50) return LogLevel.ERROR;
        if (n >= 40) return LogLevel.WARN;
        if (n >= 30) return LogLevel.INFO;
        if (n >= 20) return LogLevel.DEBUG;
        return LogLevel.TRACE;
    }

    private String extractMessage(JsonNode root) {
        for (String field : new String[]{"message", "msg", "body", "text", "log", "@message"}) {
            JsonNode node = root.get(field);
            if (node != null && node.isTextual() && !node.asText().isBlank()) return node.asText();
        }
        return null;
    }

    private String extractString(JsonNode root, String defaultVal, String... fields) {
        for (String field : fields) {
            JsonNode node = root.get(field);
            if (node != null && node.isTextual() && !node.asText().isBlank()) return node.asText();
        }
        return defaultVal;
    }
}
