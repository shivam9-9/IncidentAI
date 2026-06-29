package com.incidentai.application.service;

import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.api.dto.response.RcaReportResponse;

import java.util.UUID;

public interface RcaReportService {

    RcaReportResponse getById(UUID id);

    RcaReportResponse getByInvestigationId(UUID investigationId);

    PageResponse<RcaReportResponse> list(int page, int size);
}
