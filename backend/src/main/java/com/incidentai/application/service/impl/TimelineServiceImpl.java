package com.incidentai.application.service.impl;

import com.incidentai.domain.entity.TimelineEvent;
import com.incidentai.domain.repository.TimelineEventRepository;
import com.incidentai.infrastructure.multitenancy.TenantContext;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Records and retrieves investigation timeline events.
 *
 * Called automatically by {@link InvestigationServiceImpl} at each phase
 * transition, and by the agent-service callback webhook.
 */
@Service
public class TimelineServiceImpl {

    private final TimelineEventRepository repo;

    public TimelineServiceImpl(TimelineEventRepository repo) {
        this.repo = repo;
    }

    // ── Record events ─────────────────────────────────────────────────────────

    @Transactional
    public TimelineEvent record(
            UUID investigationId,
            String eventType,
            String title,
            String actor,
            TimelineEvent.ActorType actorType) {
        var event = TimelineEvent.create(
                investigationId, TenantContext.get(), eventType, title, actor, actorType);
        return repo.save(event);
    }

    @Transactional
    public TimelineEvent record(
            UUID investigationId,
            String eventType,
            String title,
            String description,
            String actor,
            TimelineEvent.ActorType actorType,
            String phase,
            Double confidence,
            Map<String, Object> metadata) {

        var event = TimelineEvent.create(
                investigationId, TenantContext.get(), eventType, title, actor, actorType);
        event.setDescription(description);
        event.setPhase(phase);
        event.setConfidence(confidence);
        event.setMetadata(metadata);
        return repo.save(event);
    }

    // ── Convenience factory methods ───────────────────────────────────────────

    public TimelineEvent investigationStarted(UUID investigationId, String triggeredBy) {
        return record(investigationId, "INVESTIGATION_STARTED",
                "Investigation started",
                "Investigation triggered", triggeredBy, TimelineEvent.ActorType.USER,
                null, null, null);
    }

    public TimelineEvent agentStarted(UUID investigationId, String agentName, String phase) {
        return record(investigationId, "AGENT_STARTED",
                agentName + " started",
                "Agent " + agentName + " began analysis",
                agentName, TimelineEvent.ActorType.AGENT,
                phase, null, null);
    }

    public TimelineEvent agentCompleted(UUID investigationId, String agentName, String phase,
                                        Double confidence, String finding) {
        return record(investigationId, "AGENT_COMPLETED",
                agentName + " completed",
                finding, agentName, TimelineEvent.ActorType.AGENT,
                phase, confidence, null);
    }

    public TimelineEvent humanApprovalRequested(UUID investigationId, String rootCause, double confidence) {
        return record(investigationId, "HUMAN_APPROVAL_REQUIRED",
                "Human approval requested",
                "Root cause: " + rootCause,
                "system", TimelineEvent.ActorType.SYSTEM,
                "AWAITING_APPROVAL", confidence,
                Map.of("rootCause", rootCause, "confidence", confidence));
    }

    public TimelineEvent humanDecision(UUID investigationId, String reviewer, String decision, String feedback) {
        return record(investigationId, "HUMAN_DECISION",
                "Reviewer decision: " + decision,
                feedback, reviewer, TimelineEvent.ActorType.USER,
                "REMEDIATION", null,
                Map.of("decision", decision, "reviewer", reviewer));
    }

    public TimelineEvent investigationCompleted(UUID investigationId, String rootCause, double confidence) {
        return record(investigationId, "INVESTIGATION_COMPLETED",
                "Investigation complete",
                "Root cause identified: " + rootCause,
                "system", TimelineEvent.ActorType.SYSTEM,
                "COMPLETE", confidence,
                Map.of("rootCause", rootCause, "confidence", confidence));
    }

    public TimelineEvent errorOccurred(UUID investigationId, String agentName, String errorMessage) {
        return record(investigationId, "AGENT_ERROR",
                agentName + " encountered an error",
                errorMessage, agentName, TimelineEvent.ActorType.AGENT,
                null, null, Map.of("error", errorMessage));
    }

    // ── Query ─────────────────────────────────────────────────────────────────

    @Transactional(readOnly = true)
    public List<TimelineEvent> getTimeline(UUID investigationId) {
        return repo.findByInvestigationIdOrderByOccurredAtAsc(investigationId);
    }

    @Transactional(readOnly = true)
    public List<TimelineEvent> getAgentEvents(UUID investigationId) {
        return repo.findByInvestigationIdAndActorTypeOrderByOccurredAtAsc(
                investigationId, TimelineEvent.ActorType.AGENT);
    }
}
