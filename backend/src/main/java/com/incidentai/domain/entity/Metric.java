package com.incidentai.domain.entity;

import jakarta.persistence.*;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "metrics", indexes = {
        @Index(name = "idx_metrics_timestamp",    columnList = "timestamp DESC"),
        @Index(name = "idx_metrics_service_name", columnList = "service_name"),
        @Index(name = "idx_metrics_type_ts",      columnList = "metric_type, timestamp DESC"),
        @Index(name = "idx_metrics_svc_type_ts",  columnList = "service_name, metric_type, timestamp DESC"),
})
public class Metric {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "service_name", nullable = false)
    private String serviceName;

    @Column(name = "metric_type", nullable = false, length = 50)
    private String metricType;

    @Column(nullable = false)
    private Double value;

    @Column(nullable = false)
    private Instant timestamp;

    /** Natural unit for this metric (%, ms, req/s). Stored for display purposes. */
    @Column(length = 50)
    private String unit;

    // ── accessors ─────────────────────────────────────────────────────────────

    public UUID getId() { return id; }
    public void setId(UUID id) { this.id = id; }

    public String getServiceName() { return serviceName; }
    public void setServiceName(String serviceName) { this.serviceName = serviceName; }

    public String getMetricType() { return metricType; }
    public void setMetricType(String metricType) { this.metricType = metricType; }

    public Double getValue() { return value; }
    public void setValue(Double value) { this.value = value; }

    public Instant getTimestamp() { return timestamp; }
    public void setTimestamp(Instant timestamp) { this.timestamp = timestamp; }

    public String getUnit() { return unit; }
    public void setUnit(String unit) { this.unit = unit; }
}
