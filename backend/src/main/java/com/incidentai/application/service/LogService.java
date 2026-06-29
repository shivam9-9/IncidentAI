package com.incidentai.application.service;

import com.incidentai.api.dto.request.CreateLogEntryRequest;
import com.incidentai.api.dto.response.LogEntryResponse;
import com.incidentai.api.dto.response.LogUploadResult;
import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.domain.enums.LogFormat;
import com.incidentai.domain.enums.LogLevel;
import org.springframework.web.multipart.MultipartFile;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public interface LogService {

    LogEntryResponse ingest(CreateLogEntryRequest request);

    PageResponse<LogEntryResponse> search(
            int page,
            int size,
            String serviceName,
            LogLevel level,
            String requestId,
            String traceId,
            String keyword,
            Instant start,
            Instant end);

    LogEntryResponse getById(UUID id);

    LogUploadResult upload(MultipartFile file, String serviceName, LogFormat format);

    List<String> getDistinctServiceNames();
}
