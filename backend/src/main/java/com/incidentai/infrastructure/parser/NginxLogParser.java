package com.incidentai.infrastructure.parser;

import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import org.springframework.stereotype.Component;

import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.Locale;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Parses Nginx combined / common access log format.
 *
 * Combined: %h %l %u %t "%r" %>s %b "%{Referer}i" "%{User-Agent}i"
 * Common:   %h %l %u %t "%r" %>s %b
 * With RT:  %h %l %u %t "%r" %>s %b $request_time
 *
 * Example lines:
 *   192.168.1.10 - frank [10/Oct/2000:13:55:36 -0700] "GET /index.html HTTP/1.1" 200 2326
 *   127.0.0.1 - - [15/Jan/2024:10:30:00 +0000] "POST /api/pay HTTP/1.1" 500 512 "-" "curl/7.79"
 */
@Component
public class NginxLogParser implements LogParser {

    private static final Pattern NGINX = Pattern.compile(
            "^(\\S+)" +                               // 1  remote host / IP
            " \\S+ \\S+" +                            //    ident, user
            " \\[([^\\]]+)]" +                        // 2  time [dd/Mon/yyyy:HH:mm:ss ±hhmm]
            " \"([A-Z]+) ([^\\s\"]+)[^\"]*\"" +       // 3  method  4  path
            " (\\d{3})" +                             // 5  status
            " (\\d+|-)" +                             // 6  bytes
            "(?:\\s+\"[^\"]*\"" +                     //    optional referer
            " \"[^\"]*\")?" +                         //    optional user-agent
            "(?:\\s+(\\d+\\.?\\d*))?.*$");            // 7  optional response time (seconds)

    private static final DateTimeFormatter NGINX_DATE =
            DateTimeFormatter.ofPattern("dd/MMM/yyyy:HH:mm:ss Z", Locale.ENGLISH);

    @Override
    public LogFormat getFormat() {
        return LogFormat.NGINX;
    }

    @Override
    public boolean canParse(String rawLine) {
        return rawLine != null && NGINX.matcher(rawLine).matches();
    }

    @Override
    public Optional<ParsedLogEntry> parse(String rawLine, String defaultServiceName) {
        if (rawLine == null) return Optional.empty();
        Matcher m = NGINX.matcher(rawLine);
        if (!m.matches()) return Optional.empty();

        String ip         = m.group(1);
        String timeStr    = m.group(2);
        String method     = m.group(3);
        String path       = m.group(4);
        int    status     = Integer.parseInt(m.group(5));
        String rtStr      = m.group(7);

        ParsedLogEntry entry = new ParsedLogEntry();
        entry.setRawLine(rawLine);
        entry.setFormat(LogFormat.NGINX);
        entry.setTimestamp(parseNginxTime(timeStr));
        entry.setServiceName(defaultServiceName);
        entry.setLevel(statusToLevel(status));
        entry.setMessage(method + " " + path + " → " + status);
        entry.setSourceIp(ip);
        entry.setHttpMethod(method);
        entry.setHttpPath(path.length() > 2000 ? path.substring(0, 2000) : path);
        entry.setHttpStatus(status);

        if (rtStr != null) {
            try {
                // Nginx reports response time in seconds; store as ms
                entry.setResponseTimeMs((long) (Double.parseDouble(rtStr) * 1000));
            } catch (NumberFormatException ignored) { /* skip */ }
        }
        return Optional.of(entry);
    }

    private Instant parseNginxTime(String timeStr) {
        try {
            return ZonedDateTime.parse(timeStr, NGINX_DATE).toInstant();
        } catch (DateTimeParseException e) {
            return Instant.now();
        }
    }

    private LogLevel statusToLevel(int status) {
        if (status >= 500) return LogLevel.ERROR;
        if (status >= 400) return LogLevel.WARN;
        return LogLevel.INFO;
    }
}
