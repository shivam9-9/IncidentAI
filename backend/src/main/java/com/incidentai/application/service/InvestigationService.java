package com.incidentai.application.service;

import com.incidentai.api.dto.request.StartInvestigationRequest;
import com.incidentai.api.dto.response.*;
import com.incidentai.domain.enums.InvestigationStatus;

import java.util.List;
import java.util.UUID;

public interface InvestigationService {

    InvestigationResponse start(StartInvestigationRequest request);

    InvestigationResponse getById(UUID id);

    PageResponse<InvestigationResponse> list(int page, int size, InvestigationStatus status);

    List<InvestigationResponse> listByIncident(UUID incidentId);

    InvestigationResponse cancel(UUID id);

    List<AgentFindingResponse> getFindings(UUID investigationId);

    List<RecommendationResponse> getRecommendations(UUID investigationId);
}
