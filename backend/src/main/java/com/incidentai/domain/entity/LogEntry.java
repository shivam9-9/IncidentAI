package com.incidentai.domain.entity;

import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import jakarta.persistence.*;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "log_entries", indexes = {
        @Index(name = "idx_log_entries_timestamp",  columnList = "timestamp DESC"),
        @Index(name = "idx_log_entries_service_name", columnList = "service_name"),
        @Index(name = "idx_log_entries_trace_id",   columnList = "trace_id"),
        @Index(name = "idx_log_entries_level",      columnList = "level"),
        @Index(name = "idx_log_entries_request_id", columnList = "request_id"),
})
public class LogEntry {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(nullable = false)
    private Instant timestamp;

    @Column(name = "service_name", nullable = false)
    private String serviceName;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private LogLevel level;

    @Column(nullable = false, columnDefinition = "TEXT")
    private String message;

    @Column(name = "trace_id")
    private String traceId;

    @Column(name = "request_id")
    private String requestId;

    // ── extended fields ───────────────────────────────────────────────────────

    @Column(name = "raw_line", columnDefinition = "TEXT")
    private String rawLine;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private LogFormat format = LogFormat.PLAIN;

    @Column(name = "source_ip", length = 50)
    private String sourceIp;

    @Column(name = "http_method", length = 10)
    private String httpMethod;

    @Column(name = "http_path", length = 2000)
    private String httpPath;

    @Column(name = "http_status")
    private Integer httpStatus;

    @Column(name = "response_time_ms")
    private Long responseTimeMs;

    // ── accessors ─────────────────────────────────────────────────────────────

    public UUID getId() { return id; }
    public void setId(UUID id) { this.id = id; }

    public Instant getTimestamp() { return timestamp; }
    public void setTimestamp(Instant timestamp) { this.timestamp = timestamp; }

    public String getServiceName() { return serviceName; }
    public void setServiceName(String serviceName) { this.serviceName = serviceName; }

    public LogLevel getLevel() { return level; }
    public void setLevel(LogLevel level) { this.level = level; }

    public String getMessage() { return message; }
    public void setMessage(String message) { this.message = message; }

    public String getTraceId() { return traceId; }
    public void setTraceId(String traceId) { this.traceId = traceId; }

    public String getRequestId() { return requestId; }
    public void setRequestId(String requestId) { this.requestId = requestId; }

    public String getRawLine() { return rawLine; }
    public void setRawLine(String rawLine) { this.rawLine = rawLine; }

    public LogFormat getFormat() { return format; }
    public void setFormat(LogFormat format) { this.format = format; }

    public String getSourceIp() { return sourceIp; }
    public void setSourceIp(String sourceIp) { this.sourceIp = sourceIp; }

    public String getHttpMethod() { return httpMethod; }
    public void setHttpMethod(String httpMethod) { this.httpMethod = httpMethod; }

    public String getHttpPath() { return httpPath; }
    public void setHttpPath(String httpPath) { this.httpPath = httpPath; }

    public Integer getHttpStatus() { return httpStatus; }
    public void setHttpStatus(Integer httpStatus) { this.httpStatus = httpStatus; }

    public Long getResponseTimeMs() { return responseTimeMs; }
    public void setResponseTimeMs(Long responseTimeMs) { this.responseTimeMs = responseTimeMs; }
}
