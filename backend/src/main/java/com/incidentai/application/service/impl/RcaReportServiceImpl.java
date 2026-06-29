package com.incidentai.application.service.impl;

import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.api.dto.response.RcaReportResponse;
import com.incidentai.application.service.RcaReportService;
import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class RcaReportServiceImpl implements RcaReportService {

    @Override
    public RcaReportResponse getById(UUID id) {
        throw new UnsupportedOperationException("Get RCA report not yet implemented");
    }

    @Override
    public RcaReportResponse getByInvestigationId(UUID investigationId) {
        throw new UnsupportedOperationException("Get RCA report by investigation not yet implemented");
    }

    @Override
    public PageResponse<RcaReportResponse> list(int page, int size) {
        throw new UnsupportedOperationException("List RCA reports not yet implemented");
    }
}
