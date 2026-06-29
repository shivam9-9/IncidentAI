# IncidentAI Architecture

## Overview

IncidentAI is a multi-service SaaS platform for AI-assisted production incident response. The system follows clean architecture principles with clear separation between presentation, application, domain, and infrastructure layers.

## System Architecture

```mermaid
flowchart TB
    subgraph Client
        FE[Frontend - React/Vite]
    end

    subgraph Platform
        BE[Backend - Spring Boot]
        AS[Agent Service - Python/LangGraph]
    end

    subgraph Data
        PG[(PostgreSQL)]
        RD[(Redis)]
    end

    subgraph Observability
        PR[Prometheus]
        GF[Grafana]
    end

    FE -->|REST API| BE
    BE -->|Trigger Investigation| AS
    BE --> PG
    BE --> RD
    AS -->|Fetch Evidence| BE
    BE --> PR
    AS --> PR
    PR --> GF
```

## Service Responsibilities

### Frontend (`frontend/`)

- Dashboard and incident overview
- Incident management UI
- Log explorer with search/filter
- Metrics dashboard with Recharts
- Investigation UI with agent workflow visualization
- RCA report viewer
- Settings and configuration

**State Management:** Zustand for auth/UI state, TanStack Query for server state.

### Backend (`backend/`)

Clean architecture layers:

```
com.incidentai/
├── api/              # Controllers, DTOs, mappers, exception handlers
├── application/      # Service interfaces and implementations
├── domain/           # Entities, enums, repositories
├── config/           # Spring configuration
└── infrastructure/   # External clients (agent service, etc.)
```

**Responsibilities:**
- Authentication and authorization (JWT skeleton)
- Incident CRUD
- Log and metric ingestion/query
- Investigation lifecycle management
- RCA report storage and retrieval
- Notification dispatch
- Agent orchestration (calls agent service)

### Agent Service (`agent-service/`)

LangGraph-based multi-agent pipeline:

```
incident_analyzer → log_analyzer → metrics_analyzer
    → root_cause_analyzer → recommendation_generator → report_generator
```

**Components:**
- `agents/` — Six placeholder agents with mock outputs
- `workflows/` — LangGraph state and workflow definitions
- `llm/` — LLM provider abstraction (mock implementation)
- `tools/` — Agent tools for fetching logs, metrics, incidents
- `services/` — Investigation execution framework

## Database Schema

| Entity | Description |
|--------|-------------|
| `users` | Platform users with roles |
| `incidents` | Production incidents |
| `log_entries` | Ingested application logs |
| `metrics` | Time-series metric data points |
| `investigations` | AI investigation runs |
| `agent_findings` | Individual agent analysis results |
| `recommendations` | Prioritized remediation steps |
| `rca_reports` | Generated root cause analysis reports |

See `backend/src/main/resources/db/migration/V1__init_schema.sql` for the full DDL.

## Security

- Spring Security with JWT (skeleton — filter not yet wired)
- Role-based access: `ADMIN`, `ENGINEER`, `VIEWER`
- CORS configured for local frontend origins
- Password hashing via BCrypt

## Observability

- Spring Boot Actuator + Prometheus metrics on backend
- Prometheus metrics endpoint on agent service
- Prometheus scrapes both services
- Grafana provisioned with Prometheus datasource

## Deployment

All services are containerized via Docker Compose with health checks:

- PostgreSQL and Redis as shared infrastructure
- Backend depends on PostgreSQL + Redis
- Agent service depends on backend
- Frontend (nginx) proxies `/api` to backend
- Prometheus and Grafana for monitoring

## Design Decisions

1. **Monorepo** — Single repository for coordinated development and versioning
2. **Independent services** — Each service can run standalone for local dev
3. **Scaffolding first** — Interfaces, contracts, and structure before business logic
4. **Mock AI layer** — Agent service uses deterministic mock outputs until LLM integration
5. **Flyway migrations** — Database schema managed via versioned SQL migrations

## Future Work

- JWT authentication filter and token refresh
- Real LLM integration via OpenAI-compatible API
- WebSocket/SSE for real-time investigation progress
- Log/metric ingestion pipelines (Kafka, Fluentd)
- Notification channels (Slack, PagerDuty, email)
- Agent workflow visualization in frontend
