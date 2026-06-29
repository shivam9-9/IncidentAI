package com.incidentai.infrastructure.parser;

import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;

import java.time.Instant;

/**
 * Internal representation of a successfully parsed log line.
 * Carries all extracted fields before persistence.
 */
public class ParsedLogEntry {

    private Instant timestamp;
    private String serviceName;
    private LogLevel level;
    private String message;
    private String traceId;
    private String requestId;
    private String rawLine;
    private LogFormat format;
    private String sourceIp;
    private String httpMethod;
    private String httpPath;
    private Integer httpStatus;
    private Long responseTimeMs;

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
