package com.incidentai.infrastructure.parser;

import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.Function;
import java.util.stream.Collectors;

/**
 * Orchestrates format detection and delegates to the appropriate {@link LogParser}.
 * Also builds plain-text fall-back entries for unparseable lines.
 */
@Service
public class LogParserService {

    private final Map<LogFormat, LogParser> parsers;

    public LogParserService(List<LogParser> parserList) {
        this.parsers = parserList.stream()
                .collect(Collectors.toMap(LogParser::getFormat, Function.identity()));
    }

    /**
     * Parse a single line.
     *
     * @param rawLine            the raw log text
     * @param defaultServiceName used when the format doesn't carry a service field
     * @param requestedFormat    AUTO lets the service detect automatically
     */
    public Optional<ParsedLogEntry> parse(String rawLine, String defaultServiceName,
                                          LogFormat requestedFormat) {
        if (rawLine == null || rawLine.isBlank()) return Optional.empty();

        if (requestedFormat == LogFormat.AUTO || requestedFormat == null) {
            return detectAndParse(rawLine, defaultServiceName);
        }

        LogParser parser = parsers.get(requestedFormat);
        if (parser == null) return fallback(rawLine, defaultServiceName);
        return parser.parse(rawLine, defaultServiceName).or(() -> fallback(rawLine, defaultServiceName));
    }

    /**
     * Detect format by probing each parser in priority order.
     */
    private Optional<ParsedLogEntry> detectAndParse(String rawLine, String defaultServiceName) {
        // Priority: JSON → NGINX → SPRING_BOOT → plain fallback
        for (LogFormat fmt : List.of(LogFormat.JSON, LogFormat.NGINX, LogFormat.SPRING_BOOT)) {
            LogParser parser = parsers.get(fmt);
            if (parser != null && parser.canParse(rawLine)) {
                Optional<ParsedLogEntry> result = parser.parse(rawLine, defaultServiceName);
                if (result.isPresent()) return result;
            }
        }
        return fallback(rawLine, defaultServiceName);
    }

    /**
     * Builds a minimal PLAIN entry so no lines are silently dropped.
     */
    private Optional<ParsedLogEntry> fallback(String rawLine, String defaultServiceName) {
        ParsedLogEntry entry = new ParsedLogEntry();
        entry.setRawLine(rawLine);
        entry.setFormat(LogFormat.PLAIN);
        entry.setTimestamp(Instant.now());
        entry.setServiceName(defaultServiceName != null ? defaultServiceName : "unknown");
        entry.setLevel(LogLevel.INFO);
        entry.setMessage(rawLine.length() > 4000 ? rawLine.substring(0, 4000) : rawLine);
        return Optional.of(entry);
    }
}
