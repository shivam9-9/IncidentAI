package com.incidentai.api.dto.response;

import java.util.List;

public record LogUploadResult(
        String serviceName,
        String detectedFormat,
        int totalLines,
        int parsedCount,
        int failedCount,
        List<String> parseErrors
) {}
