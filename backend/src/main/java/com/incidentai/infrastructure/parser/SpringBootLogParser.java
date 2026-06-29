package com.incidentai.infrastructure.parser;

import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Parses Spring Boot default log format:
 *
 *   2024-01-15 10:30:00.123  INFO 12345 --- [main] c.e.Service  : Message here
 *   2024-01-15T10:30:00.123Z  INFO 12345 --- [main] c.e.Service  : Message here
 *
 * Also handles the Logback pattern without PID:
 *   2024-01-15 10:30:00.123 INFO  c.e.Service - Message here
 */
@Component
public class SpringBootLogParser implements LogParser {

    // Full Spring Boot default pattern
    private static final Pattern FULL = Pattern.compile(
            "^(\\d{4}-\\d{2}-\\d{2}[T ]\\d{2}:\\d{2}:\\d{2}[.,]\\d{3}[Z+\\-\\d:]*)" +
            "\\s+(ERROR|WARN|INFO|DEBUG|TRACE)" +
            "\\s+\\d+" +
            "\\s+---\\s+\\[([^\\]]*)]" +
            "\\s+\\S+" +
            "\\s*:\\s+(.*)$");

    // Simplified pattern without PID / thread
    private static final Pattern SIMPLE = Pattern.compile(
            "^(\\d{4}-\\d{2}-\\d{2}[T ]\\d{2}:\\d{2}:\\d{2}[.,]\\d{3})" +
            "\\s+(ERROR|WARN|INFO|DEBUG|TRACE)" +
            "\\s+(.*)$");

    private static final DateTimeFormatter SPACE_FMT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss.SSS");
    private static final DateTimeFormatter COMMA_FMT =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss,SSS");

    @Override
    public LogFormat getFormat() {
        return LogFormat.SPRING_BOOT;
    }

    @Override
    public boolean canParse(String rawLine) {
        if (rawLine == null) return false;
        return FULL.matcher(rawLine).matches() || SIMPLE.matcher(rawLine).matches();
    }

    @Override
    public Optional<ParsedLogEntry> parse(String rawLine, String defaultServiceName) {
        if (rawLine == null) return Optional.empty();
        Matcher m = FULL.matcher(rawLine);
        if (m.matches()) {
            return buildEntry(rawLine, m.group(1), m.group(2), m.group(4), defaultServiceName);
        }
        m = SIMPLE.matcher(rawLine);
        if (m.matches()) {
            return buildEntry(rawLine, m.group(1), m.group(2), m.group(3), defaultServiceName);
        }
        return Optional.empty();
    }

    private Optional<ParsedLogEntry> buildEntry(String rawLine, String tsStr, String lvlStr,
                                                 String message, String defaultServiceName) {
        ParsedLogEntry entry = new ParsedLogEntry();
        entry.setRawLine(rawLine);
        entry.setFormat(LogFormat.SPRING_BOOT);
        entry.setTimestamp(parseTimestamp(tsStr));
        entry.setLevel(toLevel(lvlStr));
        entry.setMessage(message.trim());
        entry.setServiceName(defaultServiceName);
        return Optional.of(entry);
    }

    private Instant parseTimestamp(String ts) {
        ts = ts.trim();
        // ISO with Z or offset
        if (ts.contains("T")) {
            try { return Instant.parse(ts.endsWith("Z") ? ts : ts + "Z"); }
            catch (DateTimeParseException ignored) { /* fall through */ }
        }
        // "yyyy-MM-dd HH:mm:ss.SSS"
        try {
            LocalDateTime ldt = LocalDateTime.parse(ts.replace(",", "."), SPACE_FMT);
            return ldt.toInstant(ZoneOffset.UTC);
        } catch (DateTimeParseException ignored) { /* fall through */ }
        return Instant.now();
    }

    private LogLevel toLevel(String s) {
        return switch (s.toUpperCase()) {
            case "ERROR" -> LogLevel.ERROR;
            case "WARN"  -> LogLevel.WARN;
            case "DEBUG" -> LogLevel.DEBUG;
            case "TRACE" -> LogLevel.TRACE;
            default      -> LogLevel.INFO;
        };
    }
}
