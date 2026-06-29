-- ============================================================
-- V4: Multi-Tenancy, RBAC, Audit Logs, Timeline, Integrations
-- ============================================================

-- ── Tenants ─────────────────────────────────────────────────
CREATE TABLE tenants (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        VARCHAR(255) NOT NULL,
    slug        VARCHAR(100) NOT NULL UNIQUE,
    plan        VARCHAR(50)  NOT NULL DEFAULT 'FREE',
    active      BOOLEAN      NOT NULL DEFAULT TRUE,
    max_users   INTEGER      NOT NULL DEFAULT 10,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tenants_slug ON tenants (slug);

-- Insert a default tenant for backward compatibility
INSERT INTO tenants (id, name, slug, plan, active)
VALUES ('00000000-0000-0000-0000-000000000001', 'Default', 'default', 'ENTERPRISE', TRUE);

-- ── Add tenant_id to existing tables ─────────────────────────
ALTER TABLE users
    ADD COLUMN tenant_id UUID REFERENCES tenants (id) ON DELETE CASCADE,
    ADD COLUMN first_name VARCHAR(100),
    ADD COLUMN last_name  VARCHAR(100),
    ADD COLUMN active     BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN last_login TIMESTAMPTZ;

UPDATE users SET tenant_id = '00000000-0000-0000-0000-000000000001' WHERE tenant_id IS NULL;

CREATE INDEX idx_users_tenant_id ON users (tenant_id);
CREATE INDEX idx_users_email ON users (email);

ALTER TABLE incidents
    ADD COLUMN tenant_id  UUID REFERENCES tenants (id) ON DELETE CASCADE,
    ADD COLUMN assigned_to UUID REFERENCES users (id),
    ADD COLUMN tags       TEXT[];

UPDATE incidents SET tenant_id = '00000000-0000-0000-0000-000000000001' WHERE tenant_id IS NULL;
CREATE INDEX idx_incidents_tenant_id ON incidents (tenant_id);

ALTER TABLE investigations
    ADD COLUMN tenant_id    UUID REFERENCES tenants (id) ON DELETE CASCADE,
    ADD COLUMN triggered_by UUID REFERENCES users (id);

UPDATE investigations SET tenant_id = '00000000-0000-0000-0000-000000000001' WHERE tenant_id IS NULL;
CREATE INDEX idx_investigations_tenant_id ON investigations (tenant_id);

-- ── RBAC: Role Assignments ────────────────────────────────────
-- Supports per-tenant roles (overrides the legacy users.role column)
CREATE TABLE role_assignments (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
    user_id     UUID NOT NULL REFERENCES users (id)   ON DELETE CASCADE,
    role        VARCHAR(50)  NOT NULL,   -- TENANT_ADMIN | INCIDENT_MANAGER | INVESTIGATOR | APPROVER | VIEWER
    granted_by  UUID REFERENCES users (id),
    granted_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    expires_at  TIMESTAMPTZ,
    active      BOOLEAN      NOT NULL DEFAULT TRUE,
    UNIQUE (tenant_id, user_id, role)
);

CREATE INDEX idx_role_assignments_tenant_user ON role_assignments (tenant_id, user_id);

-- ── Audit Logs ────────────────────────────────────────────────
CREATE TABLE audit_logs (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID REFERENCES tenants (id),
    user_id        UUID REFERENCES users (id),
    user_email     VARCHAR(255),
    action         VARCHAR(100) NOT NULL,  -- e.g. INVESTIGATION_STARTED, INCIDENT_CREATED
    resource_type  VARCHAR(100),           -- e.g. INVESTIGATION, INCIDENT
    resource_id    VARCHAR(255),
    outcome        VARCHAR(20)  NOT NULL DEFAULT 'SUCCESS',  -- SUCCESS | FAILURE | DENIED
    ip_address     VARCHAR(50),
    user_agent     VARCHAR(500),
    request_path   VARCHAR(1000),
    details        JSONB,
    duration_ms    BIGINT,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_tenant_id    ON audit_logs (tenant_id);
CREATE INDEX idx_audit_logs_user_id      ON audit_logs (user_id);
CREATE INDEX idx_audit_logs_action       ON audit_logs (action);
CREATE INDEX idx_audit_logs_created_at   ON audit_logs (created_at DESC);
CREATE INDEX idx_audit_logs_resource     ON audit_logs (resource_type, resource_id);

-- ── Investigation Timeline ─────────────────────────────────────
CREATE TABLE timeline_events (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id UUID NOT NULL REFERENCES investigations (id) ON DELETE CASCADE,
    tenant_id        UUID REFERENCES tenants (id),
    event_type       VARCHAR(100) NOT NULL,
    title            VARCHAR(500) NOT NULL,
    description      TEXT,
    actor            VARCHAR(255),          -- agent name or user email
    actor_type       VARCHAR(50),           -- AGENT | USER | SYSTEM
    metadata         JSONB,
    confidence       DOUBLE PRECISION,
    phase            VARCHAR(100),
    occurred_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_timeline_investigation ON timeline_events (investigation_id, occurred_at);
CREATE INDEX idx_timeline_tenant        ON timeline_events (tenant_id);

-- ── Agent Reasoning Steps ─────────────────────────────────────
CREATE TABLE agent_reasoning_steps (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id VARCHAR(255) NOT NULL,
    agent_name       VARCHAR(100) NOT NULL,
    step_index       INTEGER      NOT NULL,
    step_type        VARCHAR(100) NOT NULL,   -- OBSERVATION | HYPOTHESIS | ANALYSIS | CONCLUSION | LLM_CALL | TOOL_USE
    content          TEXT         NOT NULL,
    confidence       DOUBLE PRECISION,
    duration_ms      BIGINT,
    metadata         JSONB,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_reasoning_investigation ON agent_reasoning_steps (investigation_id, agent_name);

-- ── Notifications ──────────────────────────────────────────────
CREATE TABLE notifications (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id    UUID REFERENCES tenants (id) ON DELETE CASCADE,
    user_id      UUID REFERENCES users (id)   ON DELETE CASCADE,
    type         VARCHAR(100) NOT NULL,       -- INVESTIGATION_COMPLETE | INCIDENT_CREATED | APPROVAL_REQUIRED | etc.
    title        VARCHAR(500) NOT NULL,
    message      TEXT         NOT NULL,
    resource_type VARCHAR(100),
    resource_id  VARCHAR(255),
    read         BOOLEAN      NOT NULL DEFAULT FALSE,
    read_at      TIMESTAMPTZ,
    severity     VARCHAR(50),
    action_url   VARCHAR(1000),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_notifications_user      ON notifications (user_id, read, created_at DESC);
CREATE INDEX idx_notifications_tenant    ON notifications (tenant_id, created_at DESC);

CREATE TABLE notification_preferences (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id            UUID NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
    user_id              UUID NOT NULL REFERENCES users (id)   ON DELETE CASCADE,
    email_enabled        BOOLEAN NOT NULL DEFAULT TRUE,
    slack_enabled        BOOLEAN NOT NULL DEFAULT FALSE,
    in_app_enabled       BOOLEAN NOT NULL DEFAULT TRUE,
    notify_on_critical   BOOLEAN NOT NULL DEFAULT TRUE,
    notify_on_high       BOOLEAN NOT NULL DEFAULT TRUE,
    notify_on_medium     BOOLEAN NOT NULL DEFAULT FALSE,
    notify_on_low        BOOLEAN NOT NULL DEFAULT FALSE,
    notify_investigation_start    BOOLEAN NOT NULL DEFAULT FALSE,
    notify_investigation_complete BOOLEAN NOT NULL DEFAULT TRUE,
    notify_approval_required      BOOLEAN NOT NULL DEFAULT TRUE,
    quiet_hours_start    TIME,
    quiet_hours_end      TIME,
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, user_id)
);

-- ── Slack Integration ──────────────────────────────────────────
CREATE TABLE slack_integrations (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID NOT NULL UNIQUE REFERENCES tenants (id) ON DELETE CASCADE,
    webhook_url    VARCHAR(1000) NOT NULL,
    channel        VARCHAR(255),
    bot_name       VARCHAR(100) DEFAULT 'IncidentAI',
    icon_emoji     VARCHAR(50)  DEFAULT ':warning:',
    enabled        BOOLEAN      NOT NULL DEFAULT TRUE,
    notify_on      TEXT[]       NOT NULL DEFAULT '{"CRITICAL","HIGH"}',
    created_by     UUID REFERENCES users (id),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ── Email Alert Config ─────────────────────────────────────────
CREATE TABLE email_alert_configs (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id      UUID NOT NULL UNIQUE REFERENCES tenants (id) ON DELETE CASCADE,
    enabled        BOOLEAN      NOT NULL DEFAULT TRUE,
    from_address   VARCHAR(255) NOT NULL DEFAULT 'alerts@incidentai.io',
    reply_to       VARCHAR(255),
    notify_on      TEXT[]       NOT NULL DEFAULT '{"CRITICAL","HIGH"}',
    recipients     TEXT[]       NOT NULL DEFAULT '{}',
    include_rca    BOOLEAN      NOT NULL DEFAULT TRUE,
    include_recommendations BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ── Investigation Replay Snapshots ─────────────────────────────
CREATE TABLE investigation_snapshots (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id VARCHAR(255) NOT NULL UNIQUE,
    tenant_id        UUID REFERENCES tenants (id),
    incident_title   VARCHAR(500),
    severity         VARCHAR(50),
    service_name     VARCHAR(255),
    state_json       JSONB        NOT NULL,
    agent_notes_json JSONB,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_snapshots_tenant ON investigation_snapshots (tenant_id, created_at DESC);
