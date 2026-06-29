package com.incidentai.api.mapper;

import com.incidentai.api.dto.response.*;
import com.incidentai.domain.entity.*;
import org.springframework.data.domain.Page;
import org.springframework.stereotype.Component;

@Component
public class EntityMapper {

    public UserResponse toUserResponse(User user) {
        return new UserResponse(user.getId(), user.getEmail(), user.getRole(), user.getCreatedAt());
    }

    public IncidentResponse toIncidentResponse(Incident incident) {
        return new IncidentResponse(
                incident.getId(),
                incident.getTitle(),
                incident.getDescription(),
                incident.getSeverity(),
                incident.getStatus(),
                incident.getCreatedAt(),
                incident.getUpdatedAt());
    }

    public LogEntryResponse toLogEntryResponse(LogEntry entry) {
        return new LogEntryResponse(
                entry.getId(),
                entry.getTimestamp(),
                entry.getServiceName(),
                entry.getLevel(),
                entry.getMessage(),
                entry.getTraceId(),
                entry.getRequestId(),
                entry.getFormat(),
                entry.getRawLine(),
                entry.getSourceIp(),
                entry.getHttpMethod(),
                entry.getHttpPath(),
                entry.getHttpStatus(),
                entry.getResponseTimeMs());
    }

    public MetricResponse toMetricResponse(Metric metric) {
        return new MetricResponse(
                metric.getId(),
                metric.getServiceName(),
                metric.getMetricType(),
                metric.getValue(),
                metric.getUnit(),
                metric.getTimestamp());
    }

    public InvestigationResponse toInvestigationResponse(Investigation investigation) {
        return new InvestigationResponse(
                investigation.getId(),
                investigation.getIncidentId(),
                investigation.getStatus(),
                investigation.getStartedAt(),
                investigation.getCompletedAt());
    }

    public AgentFindingResponse toAgentFindingResponse(AgentFinding finding) {
        return new AgentFindingResponse(
                finding.getId(),
                finding.getInvestigationId(),
                finding.getAgentName(),
                finding.getConfidenceScore(),
                finding.getFinding(),
                finding.getCreatedAt());
    }

    public RecommendationResponse toRecommendationResponse(Recommendation recommendation) {
        return new RecommendationResponse(
                recommendation.getId(),
                recommendation.getInvestigationId(),
                recommendation.getPriority(),
                recommendation.getRecommendation(),
                recommendation.getConfidenceScore());
    }

    public RcaReportResponse toRcaReportResponse(RcaReport report) {
        return new RcaReportResponse(
                report.getId(),
                report.getInvestigationId(),
                report.getSummary(),
                report.getRootCause(),
                report.getImpact(),
                report.getRecommendations(),
                report.getGeneratedAt());
    }

    public <T, R> PageResponse<R> toPageResponse(Page<T> page, java.util.function.Function<T, R> mapper) {
        return new PageResponse<>(
                page.getContent().stream().map(mapper).toList(),
                page.getNumber(),
                page.getSize(),
                page.getTotalElements(),
                page.getTotalPages());
    }
}
