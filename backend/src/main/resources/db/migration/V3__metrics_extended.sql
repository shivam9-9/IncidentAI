-- Extend metrics table: add unit column and better composite indexes

ALTER TABLE metrics
    ADD COLUMN IF NOT EXISTS unit VARCHAR(50);

-- Composite indexes for time-range + filter queries
CREATE INDEX IF NOT EXISTS idx_metrics_type_ts
    ON metrics (metric_type, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_metrics_svc_type_ts
    ON metrics (service_name, metric_type, timestamp DESC);
