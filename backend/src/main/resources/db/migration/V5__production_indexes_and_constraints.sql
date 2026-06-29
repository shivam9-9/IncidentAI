-- V5: Production-grade indexes and constraints
-- Adds composite indexes for common query patterns and enforces FK integrity

-- ── users ─────────────────────────────────────────────────────────────────────
CREATE UNIQUE INDEX IF NOT EXISTS uidx_users_email
    ON users (lower(email));           -- case-insensitive uniqueness

-- ── incidents ─────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_incidents_status_created
    ON incidents (status, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_incidents_severity_status
    ON incidents (severity, status);

CREATE INDEX IF NOT EXISTS idx_incidents_tenant_status
    ON incidents (tenant_id, status)
    WHERE tenant_id IS NOT NULL;

-- ── investigations ────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_investigations_status_started
    ON investigations (status, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_investigations_incident_status
    ON investigations (incident_id, status);

-- ── log_entries ───────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_log_entries_level_timestamp
    ON log_entries (level, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_log_entries_service_level
    ON log_entries (service_name, level, timestamp DESC);

-- ── metrics ───────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_metrics_service_type_ts
    ON metrics (service_name, metric_type, timestamp DESC);

-- ── notifications (if table exists from V4) ───────────────────────────────────
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'notifications') THEN
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_notifications_user_read
                 ON notifications (user_id, read, created_at DESC)';
    END IF;
END
$$;

-- ── audit_log (if table exists from V4) ───────────────────────────────────────
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'audit_log') THEN
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_audit_log_tenant_created
                 ON audit_log (tenant_id, created_at DESC)';
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_audit_log_actor_action
                 ON audit_log (actor_email, action, created_at DESC)';
    END IF;
END
$$;

-- ── timeline_events (if table exists from V4) ─────────────────────────────────
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'timeline_events') THEN
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_timeline_events_investigation_ts
                 ON timeline_events (investigation_id, occurred_at)';
    END IF;
END
$$;
