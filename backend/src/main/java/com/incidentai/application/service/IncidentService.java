package com.incidentai.application.service;

import com.incidentai.api.dto.request.CreateIncidentRequest;
import com.incidentai.api.dto.request.UpdateIncidentRequest;
import com.incidentai.api.dto.response.IncidentResponse;
import com.incidentai.api.dto.response.IncidentStatsResponse;
import com.incidentai.api.dto.response.PageResponse;
import com.incidentai.domain.enums.IncidentSeverity;
import com.incidentai.domain.enums.IncidentStatus;

import java.util.UUID;

public interface IncidentService {

    IncidentResponse create(CreateIncidentRequest request);

    IncidentResponse getById(UUID id);

    PageResponse<IncidentResponse> list(int page, int size, IncidentStatus status, IncidentSeverity severity);

    IncidentResponse update(UUID id, UpdateIncidentRequest request);

    void delete(UUID id);

    IncidentStatsResponse getStats();
}
