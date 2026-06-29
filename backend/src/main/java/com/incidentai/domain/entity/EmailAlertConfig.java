package com.incidentai.domain.entity;

import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

@Entity
@Table(name = "email_alert_configs")
public class EmailAlertConfig {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "tenant_id", nullable = false, unique = true)
    private UUID tenantId;

    @Column(nullable = false)
    private boolean enabled = true;

    @Column(name = "from_address", nullable = false, length = 255)
    private String fromAddress = "alerts@incidentai.io";

    @Column(name = "reply_to", length = 255)
    private String replyTo;

    @JdbcTypeCode(SqlTypes.ARRAY)
    @Column(name = "notify_on", columnDefinition = "text[]")
    private List<String> notifyOn = List.of("CRITICAL", "HIGH");

    @JdbcTypeCode(SqlTypes.ARRAY)
    @Column(columnDefinition = "text[]")
    private List<String> recipients = List.of();

    @Column(name = "include_rca", nullable = false)
    private boolean includeRca = true;

    @Column(name = "include_recommendations", nullable = false)
    private boolean includeRecommendations = true;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    @PrePersist void onCreate() { createdAt = updatedAt = Instant.now(); }
    @PreUpdate  void onUpdate() { updatedAt = Instant.now(); }

    public UUID getId() { return id; }
    public UUID getTenantId() { return tenantId; }
    public void setTenantId(UUID t) { this.tenantId = t; }
    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean e) { this.enabled = e; }
    public String getFromAddress() { return fromAddress; }
    public void setFromAddress(String f) { this.fromAddress = f; }
    public String getReplyTo() { return replyTo; }
    public void setReplyTo(String r) { this.replyTo = r; }
    public List<String> getNotifyOn() { return notifyOn; }
    public void setNotifyOn(List<String> n) { this.notifyOn = n; }
    public List<String> getRecipients() { return recipients; }
    public void setRecipients(List<String> r) { this.recipients = r; }
    public boolean isIncludeRca() { return includeRca; }
    public void setIncludeRca(boolean b) { this.includeRca = b; }
    public boolean isIncludeRecommendations() { return includeRecommendations; }
    public void setIncludeRecommendations(boolean b) { this.includeRecommendations = b; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getUpdatedAt() { return updatedAt; }
}
