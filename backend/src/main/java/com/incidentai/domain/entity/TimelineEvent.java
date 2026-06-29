package com.incidentai.domain.entity;

import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

@Entity
@Table(name = "timeline_events")
public class TimelineEvent {

    public enum ActorType { AGENT, USER, SYSTEM }

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "investigation_id", nullable = false)
    private UUID investigationId;

    @Column(name = "tenant_id")
    private UUID tenantId;

    @Column(name = "event_type", nullable = false, length = 100)
    private String eventType;

    @Column(nullable = false, length = 500)
    private String title;

    @Column(columnDefinition = "TEXT")
    private String description;

    @Column(length = 255)
    private String actor;

    @Enumerated(EnumType.STRING)
    @Column(name = "actor_type", length = 50)
    private ActorType actorType;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(columnDefinition = "jsonb")
    private Map<String, Object> metadata;

    private Double confidence;

    @Column(length = 100)
    private String phase;

    @Column(name = "occurred_at", nullable = false)
    private Instant occurredAt;

    @PrePersist void onCreate() { if (occurredAt == null) occurredAt = Instant.now(); }

    // ── Factory ───────────────────────────────────────────────────────────────
    public static TimelineEvent create(
            UUID investigationId, UUID tenantId,
            String eventType, String title, String actor, ActorType actorType) {
        var e = new TimelineEvent();
        e.investigationId = investigationId;
        e.tenantId = tenantId;
        e.eventType = eventType;
        e.title = title;
        e.actor = actor;
        e.actorType = actorType;
        e.occurredAt = Instant.now();
        return e;
    }

    public UUID getId() { return id; }
    public UUID getInvestigationId() { return investigationId; }
    public void setInvestigationId(UUID investigationId) { this.investigationId = investigationId; }
    public UUID getTenantId() { return tenantId; }
    public void setTenantId(UUID tenantId) { this.tenantId = tenantId; }
    public String getEventType() { return eventType; }
    public void setEventType(String eventType) { this.eventType = eventType; }
    public String getTitle() { return title; }
    public void setTitle(String title) { this.title = title; }
    public String getDescription() { return description; }
    public void setDescription(String description) { this.description = description; }
    public String getActor() { return actor; }
    public void setActor(String actor) { this.actor = actor; }
    public ActorType getActorType() { return actorType; }
    public void setActorType(ActorType actorType) { this.actorType = actorType; }
    public Map<String, Object> getMetadata() { return metadata; }
    public void setMetadata(Map<String, Object> metadata) { this.metadata = metadata; }
    public Double getConfidence() { return confidence; }
    public void setConfidence(Double confidence) { this.confidence = confidence; }
    public String getPhase() { return phase; }
    public void setPhase(String phase) { this.phase = phase; }
    public Instant getOccurredAt() { return occurredAt; }
    public void setOccurredAt(Instant occurredAt) { this.occurredAt = occurredAt; }
}
