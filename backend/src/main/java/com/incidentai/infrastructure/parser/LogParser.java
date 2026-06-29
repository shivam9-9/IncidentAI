package com.incidentai.infrastructure.parser;

import com.incidentai.domain.enums.LogFormat;

import java.util.Optional;

/**
 * Strategy interface for format-specific log parsers.
 */
public interface LogParser {

    LogFormat getFormat();

    /**
     * Returns true if this parser can handle the given raw line.
     */
    boolean canParse(String rawLine);

    /**
     * Parses a single raw log line. Returns empty if the line cannot be parsed.
     */
    Optional<ParsedLogEntry> parse(String rawLine, String defaultServiceName);
}
