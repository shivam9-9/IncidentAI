-- IncidentAI initial schema

CREATE TABLE users (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email       VARCHAR(255) NOT NULL UNIQUE,
    password    VARCHAR(255) NOT NULL,
    role        VARCHAR(50)  NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE incidents (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title       VARCHAR(500) NOT NULL,
    description TEXT,
    severity    VARCHAR(50)  NOT NULL,
    status      VARCHAR(50)  NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE TABLE log_entries (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    timestamp    TIMESTAMPTZ  NOT NULL,
    service_name VARCHAR(255) NOT NULL,
    level        VARCHAR(50)  NOT NULL,
    message      TEXT         NOT NULL,
    trace_id     VARCHAR(255),
    request_id   VARCHAR(255)
);

CREATE INDEX idx_log_entries_timestamp ON log_entries (timestamp DESC);
CREATE INDEX idx_log_entries_service_name ON log_entries (service_name);
CREATE INDEX idx_log_entries_trace_id ON log_entries (trace_id);

CREATE TABLE metrics (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    service_name VARCHAR(255) NOT NULL,
    metric_type  VARCHAR(100) NOT NULL,
    value        DOUBLE PRECISION NOT NULL,
    timestamp    TIMESTAMPTZ  NOT NULL
);

CREATE INDEX idx_metrics_timestamp ON metrics (timestamp DESC);
CREATE INDEX idx_metrics_service_name ON metrics (service_name);

CREATE TABLE investigations (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id  UUID NOT NULL REFERENCES incidents (id) ON DELETE CASCADE,
    status       VARCHAR(50) NOT NULL,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX idx_investigations_incident_id ON investigations (incident_id);

CREATE TABLE agent_findings (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id  UUID NOT NULL REFERENCES investigations (id) ON DELETE CASCADE,
    agent_name        VARCHAR(255) NOT NULL,
    confidence_score  DOUBLE PRECISION NOT NULL,
    finding           TEXT NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_agent_findings_investigation_id ON agent_findings (investigation_id);

CREATE TABLE recommendations (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id  UUID NOT NULL REFERENCES investigations (id) ON DELETE CASCADE,
    priority          VARCHAR(50) NOT NULL,
    recommendation    TEXT NOT NULL,
    confidence_score  DOUBLE PRECISION NOT NULL
);

CREATE INDEX idx_recommendations_investigation_id ON recommendations (investigation_id);

CREATE TABLE rca_reports (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    investigation_id  UUID NOT NULL UNIQUE REFERENCES investigations (id) ON DELETE CASCADE,
    summary           TEXT NOT NULL,
    root_cause        TEXT NOT NULL,
    impact            TEXT NOT NULL,
    recommendations   TEXT NOT NULL,
    generated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
