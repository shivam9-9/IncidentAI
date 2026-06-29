package com.incidentai.application.service.impl;

import com.incidentai.api.dto.request.StartInvestigationRequest;
import com.incidentai.api.dto.response.*;
import com.incidentai.api.exception.ResourceNotFoundException;
import com.incidentai.application.service.InvestigationService;
import com.incidentai.domain.entity.Investigation;
import com.incidentai.domain.enums.InvestigationStatus;
import com.incidentai.domain.repository.IncidentRepository;
import com.incidentai.domain.repository.InvestigationRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.client.RestClient;

import java.time.Instant;
import java.util.*;

@Service
public class InvestigationServiceImpl implements InvestigationService {

    private static final Logger log = LoggerFactory.getLogger(InvestigationServiceImpl.class);

    private final InvestigationRepository investigationRepo;
    private final IncidentRepository      incidentRepo;
    private final RestClient              agentServiceClient;

    public InvestigationServiceImpl(
            InvestigationRepository investigationRepo,
            IncidentRepository incidentRepo,
            RestClient agentServiceRestClient) {
        this.investigationRepo  = investigationRepo;
        this.incidentRepo       = incidentRepo;
        this.agentServiceClient = agentServiceRestClient;
    }

    @Override
    @Transactional
    public InvestigationResponse start(StartInvestigationRequest req) {
        var incident = incidentRepo.findById(req.incidentId())
                .orElseThrow(() -> new ResourceNotFoundException("Incident not found: " + req.incidentId()));

        // Persist the investigation record
        var inv = new Investigation();
        inv.setIncidentId(req.incidentId());
        inv.setStatus(InvestigationStatus.PENDING);
        inv = investigationRepo.save(inv);

        // Dispatch asynchronously to agent-service (fire-and-forget start)
        try {
            Map<String, Object> payload = new LinkedHashMap<>();
            payload.put("investigation_id", inv.getId().toString());
            payload.put("incident_id",      incident.getId().toString());
            payload.put("incident_title",   incident.getTitle());
            payload.put("incident_description", incident.getDescription());
            payload.put("severity",         incident.getSeverity().name());
            payload.put("service_name",     "unknown");

            agentServiceClient.post()
                    .uri("/api/v2/investigations/start")
                    .body(payload)
                    .retrieve()
                    .toBodilessEntity();

            // Mark as RUNNING after successful dispatch
            inv.setStatus(InvestigationStatus.RUNNING);
            inv = investigationRepo.save(inv);

        } catch (Exception ex) {
            log.error("[investigation] Failed to dispatch to agent-service for inv={}: {}", inv.getId(), ex.getMessage());
            inv.setStatus(InvestigationStatus.FAILED);
            investigationRepo.save(inv);
        }

        return toResponse(inv);
    }

    @Override
    @Transactional(readOnly = true)
    public InvestigationResponse getById(UUID id) {
        var inv = investigationRepo.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Investigation not found: " + id));
        return toResponse(inv);
    }

    @Override
    @Transactional(readOnly = true)
    public PageResponse<InvestigationResponse> list(int page, int size, InvestigationStatus status) {
        var pageable = PageRequest.of(page, Math.min(size, 100),
                Sort.by(Sort.Direction.DESC, "startedAt"));
        Page<Investigation> result = (status != null)
                ? investigationRepo.findByStatus(status, pageable)
                : investigationRepo.findAll(pageable);
        return new PageResponse<>(
                result.getContent().stream().map(this::toResponse).toList(),
                result.getNumber(),
                result.getSize(),
                result.getTotalElements(),
                result.getTotalPages());
    }

    @Override
    @Transactional(readOnly = true)
    public List<InvestigationResponse> listByIncident(UUID incidentId) {
        return investigationRepo.findByIncidentId(incidentId)
                .stream().map(this::toResponse).toList();
    }

    @Override
    @Transactional
    public InvestigationResponse cancel(UUID id) {
        var inv = investigationRepo.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Investigation not found: " + id));

        if (inv.getStatus() == InvestigationStatus.COMPLETED
                || inv.getStatus() == InvestigationStatus.FAILED
                || inv.getStatus() == InvestigationStatus.CANCELLED) {
            return toResponse(inv);
        }

        try {
            agentServiceClient.delete()
                    .uri("/api/v2/investigations/{id}", id)
                    .retrieve()
                    .toBodilessEntity();
        } catch (Exception ex) {
            log.warn("[investigation] Agent-service cancel call failed for inv={}: {}", id, ex.getMessage());
        }

        inv.setStatus(InvestigationStatus.CANCELLED);
        inv.setCompletedAt(Instant.now());
        return toResponse(investigationRepo.save(inv));
    }

    @Override
    @Transactional(readOnly = true)
    public List<AgentFindingResponse> getFindings(UUID investigationId) {
        investigationRepo.findById(investigationId)
                .orElseThrow(() -> new ResourceNotFoundException("Investigation not found: " + investigationId));
        // Findings are fetched from agent-service result
        return List.of();
    }

    @Override
    @Transactional(readOnly = true)
    public List<RecommendationResponse> getRecommendations(UUID investigationId) {
        investigationRepo.findById(investigationId)
                .orElseThrow(() -> new ResourceNotFoundException("Investigation not found: " + investigationId));
        return List.of();
    }

    private InvestigationResponse toResponse(Investigation inv) {
        return new InvestigationResponse(
                inv.getId(),
                inv.getIncidentId(),
                inv.getStatus(),
                inv.getStartedAt(),
                inv.getCompletedAt());
    }

}
