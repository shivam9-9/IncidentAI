# IncidentAI — Complete Project Guide (A → Z)

> **Purpose:** Use this document to explain IncidentAI in interviews, demos, and architecture reviews.  
> Content is ordered from **simple → advanced**. Read top-to-bottom for a natural learning curve.

---

## Table of Contents

1. [Level 0 — 30-Second Pitch](#level-0--30-second-pitch)
2. [Level 1 — What Is IncidentAI?](#level-1--what-is-incidentai)
3. [Level 2 — What Problems Does It Solve?](#level-2--what-problems-does-it-solve)
4. [Level 3 — Core Features (Product View)](#level-3--core-features-product-view)
5. [Level 4 — High-Level Architecture](#level-4--high-level-architecture)
6. [Level 5 — Tech Stack & Why We Chose Each](#level-5--tech-stack--why-we-chose-each)
7. [Level 6 — Monorepo Structure](#level-6--monorepo-structure)
8. [Level 7 — How Everything Is Connected](#level-7--how-everything-is-connected)
9. [Level 8 — End-to-End Data Flow](#level-8--end-to-end-data-flow)
10. [Level 9 — Multi-Agent AI Pipeline (Deep Dive)](#level-9--multi-agent-ai-pipeline-deep-dive)
11. [Level 10 — Real-Life Scenario (Step-by-Step)](#level-10--real-life-scenario-step-by-step)
12. [Level 11 — Production Integration Guide](#level-11--production-integration-guide)
13. [Level 12 — Security, Tenancy & Governance](#level-12--security-tenancy--governance)
14. [Level 13 — Observability & Operations](#level-13--observability--operations)
15. [Level 14 — Interview Talking Points & Q&A](#level-14--interview-talking-points--qa)
16. [Level 15 — Demo Script (10 Minutes)](#level-15--demo-script-10-minutes)
17. [Appendix — Ports, URLs & Key APIs](#appendix--ports-urls--key-apis)

---

## Level 0 — 30-Second Pitch

> **IncidentAI is a multi-agent SaaS platform that automates production incident investigation and root cause analysis.**  
> When an outage happens, specialized AI agents analyze logs, metrics, and database signals in parallel, synthesize a root cause with confidence scores, pause for human approval, and produce an actionable RCA report — reducing MTTR from hours to minutes while keeping engineers in control.

**One-liner for resume/LinkedIn:**  
*AI-powered incident response platform using LangGraph multi-agent orchestration, Spring Boot, and React.*

---

## Level 1 — What Is IncidentAI?

IncidentAI is an **intelligent incident response and RCA (Root Cause Analysis) platform** designed for SRE, DevOps, and platform engineering teams.

It is **not** just a chatbot. It is a **structured investigation system** that:

1. **Captures** incidents (title, severity, service, description)
2. **Ingests** observability data (logs, metrics)
3. **Runs** a coordinated multi-agent investigation (LangGraph)
4. **Explains** its reasoning (agent reasoning viewer, timeline, confidence scores)
5. **Requires human approval** before final remediation recommendations
6. **Delivers** RCA reports (Markdown/PDF) and notifications (Slack, email, in-app)
7. **Audits** every action for compliance (audit logs, RBAC, multi-tenancy)

Think of it as: **PagerDuty + Datadog investigation workflow + AI copilot + RCA documentation — in one product.**

---

## Level 2 — What Problems Does It Solve?

| Pain in Production | How IncidentAI Helps |
|--------------------|----------------------|
| Engineers manually grep logs under pressure | Log Investigator agent detects anomalies and error spikes automatically |
| Metrics and logs analyzed in silos | Multiple agents run in parallel and share findings via structured notes |
| RCA docs written after the fact, inconsistently | Remediation Specialist generates standardized RCA with recommendations |
| No visibility into *why* AI said something | Reasoning viewer shows every agent step (observation → hypothesis → conclusion) |
| AI recommendations deployed without review | Human approval node pauses workflow before remediation |
| No audit trail for who did what | Immutable audit logs + tenant-scoped RBAC |
| High MTTR on recurring incident types | Investigation replay + snapshots for regression and learning |

**Business outcome:** Faster resolution, consistent RCAs, lower on-call burnout, better postmortem quality.

---

## Level 3 — Core Features (Product View)

### Operations
- **Dashboard** — KPIs, severity charts, incident trends, MTTR
- **Incident management** — CRUD, severity (Critical/High/Medium/Low), status workflow
- **Log explorer** — Search, filter, ingest structured logs (JSON, Spring Boot, Nginx)
- **Metrics dashboard** — Time series, summaries, anomaly-friendly views

### AI Investigation
- **Multi-agent workflow** — 6 specialized agents orchestrated by LangGraph
- **Agent workflow visualization** — Live graph of agent status and confidence
- **Reasoning viewer** — Expandable trace of each agent's thought process
- **Confidence scores** — Per-phase and overall RCA confidence
- **Human approval gate** — Approve / reject / skip before remediation
- **Investigation replay** — Re-run past investigations for testing or comparison

### Enterprise / SaaS
- **Multi-tenancy** — Tenant isolation via `X-Tenant-ID` header
- **RBAC** — Tenant Admin, Incident Manager, Investigator, Approver, Viewer
- **Audit logs** — Who did what, when, on which resource
- **Notifications** — In-app (SSE), Slack webhooks, email alerts
- **RCA reports** — Stored reports with export

---

## Level 4 — High-Level Architecture

IncidentAI is a **monorepo** with **three application services** and **shared infrastructure**.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              USER / ON-CALL ENGINEER                         │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ HTTPS
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  FRONTEND (React 19 + Vite + shadcn/ui)                                      │
│  Port: 5173 (dev) / 80 (Docker)                                              │
│  • Dashboard, Incidents, Investigations, Reports, Settings                   │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ REST /api/v1  +  /api/v2
                    ┌───────────────┴───────────────┐
                    ▼                               ▼
┌──────────────────────────────┐   ┌──────────────────────────────────────────┐
│  BACKEND (Spring Boot 3.4)    │   │  AGENT SERVICE (FastAPI + LangGraph)      │
│  Port: 8080/8081              │   │  Port: 8000                               │
│  Context: /api                │   │  • Multi-agent investigation pipeline     │
│  • Incidents, logs, metrics   │◄──┤  • LLM integration (OpenAI-compatible)    │
│  • Auth, RBAC, audit, notify  │   │  • Reasoning, replay, confidence APIs     │
│  • Timeline, tenants          │   │  • SSE streaming for live progress        │
└───────────────┬──────────────┘   └──────────────────────────────────────────┘
                │
        ┌───────┴───────┐
        ▼               ▼
┌──────────────┐  ┌──────────────┐  ┌─────────────────────────────────────────┐
│ PostgreSQL   │  │ Redis        │  │ Observability (optional)                 │
│ • All domain │  │ • Cache      │  │ Prometheus + Grafana                     │
│   entities   │  │ • Pub/sub    │  │ Actuator metrics on backend & agent-svc  │
│ • Flyway DDL │  │   for SSE    │  └─────────────────────────────────────────┘
└──────────────┘  └──────────────┘
```

### Design principle: **Separation of concerns**

| Layer | Role |
|-------|------|
| **Frontend** | UX, visualization, user actions |
| **Backend** | Source of truth, persistence, auth, integrations, orchestration entry |
| **Agent service** | AI reasoning, LangGraph workflow, non-deterministic compute |
| **PostgreSQL** | Durable storage |
| **Redis** | Real-time notifications, horizontal scaling helpers |

**Why split backend and agent-service?**  
Java excels at enterprise APIs, transactions, and security. Python excels at AI/ML ecosystems (LangChain, LangGraph). Each service scales independently — you can scale GPU/LLM workers without scaling the API tier.

---

## Level 5 — Tech Stack & Why We Chose Each

### Frontend

| Technology | Why |
|------------|-----|
| **React 19** | Component model, large ecosystem, great for dashboards |
| **TypeScript** | Type safety for complex domain models (incidents, investigations) |
| **Vite** | Fast dev server, simple proxy to backend/agent-service |
| **shadcn/ui + Tailwind** | Professional SaaS UI quickly; dark mode, accessibility via Radix |
| **TanStack Query** | Server state, caching, loading/error for API calls |
| **Zustand** | Lightweight client state (auth, sidebar, theme) |
| **Recharts** | Incident trends, severity charts, MTTR visualization |
| **React Router v7** | SPA routing for dashboard sections |

### Backend

| Technology | Why |
|------------|-----|
| **Java 21** | LTS, records, virtual threads-ready, enterprise standard |
| **Spring Boot 3.4** | Mature REST, security, JPA, actuator, mail, WebFlux |
| **PostgreSQL 16** | ACID, JSONB for metadata, strong for multi-tenant SaaS |
| **Redis 7** | Pub/sub for notification fan-out across instances |
| **Flyway** | Versioned, repeatable database migrations |
| **Spring Security + JWT** | Industry-standard auth (skeleton wired, RBAC integrated) |
| **Spring AOP** | Declarative audit logging via `@AuditAction` |
| **WebClient (WebFlux)** | Non-blocking Slack webhook calls |
| **Spring Mail** | HTML email alerts |

### Agent Service

| Technology | Why |
|------------|-----|
| **Python 3.11+** | Native home for AI libraries |
| **FastAPI** | Async, OpenAPI docs, high performance |
| **LangGraph 1.x** | Stateful multi-agent graphs, checkpoints, `interrupt()` for human approval |
| **LangChain** | LLM abstraction, structured output parsing |
| **Pydantic v2** | Strict schemas for agent outputs |
| **Tenacity** | Retries for rate limits / transient LLM failures |
| **ReportLab / Markdown** | PDF and Markdown RCA export |

### Infrastructure

| Technology | Why |
|------------|-----|
| **Docker Compose** | One-command local + demo environment |
| **Prometheus + Grafana** | Standard cloud-native observability |
| **Nginx (prod frontend)** | Static SPA + API reverse proxy |

---

## Level 6 — Monorepo Structure

```
IncidentAI/
├── frontend/          # React SPA
├── backend/           # Spring Boot API
├── agent-service/     # Python LangGraph agents
├── infra/             # Docker, Prometheus, Grafana configs
├── docs/              # Architecture, API, this guide
└── docker-compose.yml # Full stack orchestration
```

### Backend (Clean Architecture)

```
com.incidentai/
├── api/                 # REST controllers, DTOs
├── application/         # Business services
├── domain/              # Entities, enums, repositories
├── config/              # Spring configuration
└── infrastructure/      # Multitenancy, audit, RBAC, Slack, email, clients
```

### Agent Service

```
app/
├── agents/specialists/  # Incident Commander, Log/Metrics/DB Investigators, RCA, Remediation
├── workflows/multi_agent/  # LangGraph graph, state, routing, memory, human approval
├── llm/                 # OpenAI-compatible client, token tracking, schemas
├── reasoning/           # Agent reasoning trace collector
├── replay/              # Investigation snapshots & replay
├── services/            # MultiAgentExecutor (sync, async, SSE)
└── api/                 # routes v1, v2, features
```

---

## Level 7 — How Everything Is Connected

### Local development (your current setup)

| Client request | Vite proxy | Target |
|----------------|------------|--------|
| `/api/v1/incidents` | → `localhost:8081` | Spring Boot backend |
| `/api/v1/logs` | → `localhost:8081` | Spring Boot backend |
| `/api/v2/investigations/execute` | → `localhost:8000` | Agent service |
| `/api/v2/reasoning/{id}` | → `localhost:8000` | Agent service |

### Docker production-like setup

| Client request | Nginx | Target |
|----------------|-------|--------|
| `/` | Static files | React build |
| `/api/v1/*` | Proxy | `backend:8080/api/v1/*` |
| `/api/v2/*` | **Needs gateway rule** | `agent-service:8000/api/v2/*` |

> **Note:** In Docker, add an nginx location block for `/api/v2/` → agent-service, or use an API gateway (Kong, AWS ALB path rules).

### Service-to-service

```
Frontend ──REST──► Backend ──REST──► Agent Service
                      │                    │
                      │◄── fetch logs ─────┤ (via BACKEND_BASE_URL)
                      │◄── fetch metrics ──┤
                      ▼
                 PostgreSQL / Redis
```

The agent service can call back to the backend (`BACKEND_BASE_URL=http://backend:8080/api`) to pull logs and metrics for the investigation window.

---

## Level 8 — End-to-End Data Flow

### Flow A — Create and track an incident

```
1. Engineer creates incident in UI
2. POST /api/v1/incidents  →  Backend
3. Backend validates, sets tenant_id, persists to PostgreSQL
4. Optional: Slack/email notification fired (NotificationService)
5. AuditAspect logs INCIDENT_CREATED
6. UI refreshes dashboard stats via GET /api/v1/incidents/stats
```

### Flow B — Ingest observability data

```
Logs:
  App / Fluent Bit / Logstash  →  POST /api/v1/logs/ingest  →  log_entries table

Metrics:
  Prometheus remote write / custom agent  →  POST /api/v1/metrics  →  metrics table
  (Demo: POST /api/v1/metrics/seed generates sample time series)
```

### Flow C — Run AI investigation (core flow)

```
1. User clicks "Start Investigation" (or backend triggers on CRITICAL incident)
2. POST /api/v2/investigations/execute  →  Agent Service
   Payload: incident_title, severity, service_name, optional raw_logs/raw_metrics

3. MultiAgentExecutor creates investigation_id + LangGraph thread_id

4. LangGraph runs:
   incident_commander → routes to parallel investigators → root_cause_specialist
   → human_approval (INTERRUPT) → remediation_specialist → END

5. Each agent:
   - Runs deterministic detectors (log/metrics engines)
   - Optionally calls LLM for synthesis (structured Pydantic output)
   - Writes AgentNote to shared state (agent-to-agent communication)
   - ReasoningTracker records steps for UI

6. On completion:
   - Snapshot saved (InvestigationSnapshotStore) for replay
   - Result available at GET /api/v2/investigations/{id}/result

7. Backend (future/full integration):
   - Persists investigation, findings, RCA to PostgreSQL
   - TimelineService records events
   - Notifications to approvers
```

### Flow D — Human approval

```
1. Workflow hits human_approval_node → LangGraph interrupt()
2. Status = AWAITING_APPROVAL, review_data exposed via GET .../status
3. Approver reviews root cause in UI
4. POST /api/v2/investigations/{id}/approve  { decision: APPROVED | REJECTED }
5. Graph resumes with Command(resume=...) → remediation_specialist runs
6. Final RCA report generated
```

### Flow E — View reasoning & confidence

```
GET /api/v2/reasoning/{investigation_id}     → all agent traces
GET /api/v2/confidence/{investigation_id}    → aggregated scores + interpretation
GET /api/v1/investigations/{id}/timeline       → chronological events (backend)
```

---

## Level 9 — Multi-Agent AI Pipeline (Deep Dive)

### Agent roles

| Agent | Responsibility |
|-------|----------------|
| **Incident Commander** | Triage, classify incident, decide which investigators to dispatch |
| **Log Investigator** | Error spikes, timeouts, repeated patterns, anomaly detection |
| **Metrics Investigator** | CPU/memory/latency/error-rate spikes, trend analysis |
| **Database Investigator** | Slow queries, connection pool issues, lock contention signals |
| **Root Cause Specialist** | Correlates all evidence → primary cause + contributing factors |
| **Human Approval** | Pause gate — not an LLM agent, a workflow node |
| **Remediation Specialist** | Prioritized recommendations + RCA report (PDF/Markdown) |

### LangGraph features used

| Feature | Purpose |
|---------|---------|
| **Shared state (`MultiAgentState`)** | All agents read/write same investigation context |
| **Conditional routing** | Commander dispatches only needed investigators |
| **Parallel branches** | Log + metrics + DB run concurrently |
| **MemorySaver checkpoint** | Resume after human approval |
| **InMemoryStore (episodic memory)** | Cross-investigation learnings |
| **AgentNote broadcast** | Structured inter-agent messages (ALERT, FINDING, HANDOFF) |
| **interrupt()** | Human-in-the-loop without losing state |

### Two-tier memory

1. **Working memory** — Per investigation (current state in LangGraph)
2. **Episodic memory** — Patterns learned across past investigations

### LLM integration

- Provider: OpenAI-compatible (OpenAI, Groq, Ollama, Azure OpenAI)
- **Mock provider** for demos/CI — no API key needed
- Structured outputs via Pydantic schemas
- Retries + token budget tracking
- Graceful fallback if LLM fails (deterministic engines still produce results)

---

## Level 10 — Real-Life Scenario (Step-by-Step)

### Scenario: E-commerce checkout fails during flash sale

**Context:**  
`orders-api` returns 503 errors. Payment success rate drops 40%. PagerDuty pages on-call at 10:42 PM.

---

#### Phase 1 — Detection & incident creation (0–2 min)

| Actor | Action |
|-------|--------|
| **PagerDuty / Datadog alert** | Webhook → IncidentAI `POST /api/v1/incidents` (via integration) |
| **IncidentAI** | Creates CRITICAL incident: "Checkout 503 - orders-api" |
| **Slack** | `#incidents` channel gets Block Kit alert |
| **On-call engineer** | Opens IncidentAI dashboard, sees red KPI spike |

**Without IncidentAI:** Engineer opens 5 tabs (PagerDuty, Grafana, Kibana, AWS, runbook).

**With IncidentAI:** Single dashboard with severity, service, timeline starting.

---

#### Phase 2 — Observability ingestion (ongoing)

| Data source | Integration |
|-------------|-------------|
| **Application logs** | Fluent Bit ships JSON logs → `POST /api/v1/logs/ingest` |
| **Metrics** | Prometheus federation or push → metrics API |
| **Traces (future)** | OpenTelemetry → trace_id linked in log entries |

Engineer clicks **Start Investigation** on the incident.

---

#### Phase 3 — Multi-agent investigation (2–8 min)

```
10:42:00  Incident Commander: "HIGH severity DB-related incident → dispatch log, metrics, DB agents"

10:42:05  Log Investigator:
          - 47× "Connection pool exhausted" in 8 minutes
          - Posts ALERT note to Root Cause Specialist

10:42:08  Metrics Investigator (parallel):
          - DB response time: 0.3s → 12s
          - Error rate: 2% → 38%
          - CPU stable → not CPU-bound

10:42:12  Database Investigator (parallel):
          - Slow query pattern on orders.created_at (missing index hypothesis)

10:42:30  Root Cause Specialist:
          - Primary cause: connection pool exhaustion + slow query + traffic spike
          - Confidence: 87%

10:42:31  Human Approval: PAUSED — waiting for engineer review
```

Engineer opens **Reasoning tab** — sees exactly which log lines and metric spikes led to the conclusion.

---

#### Phase 4 — Human approval (1–2 min)

Engineer reviews:
- Root cause statement
- Confidence meter (87%)
- Contributing factors

Clicks **Approve** → workflow resumes.

---

#### Phase 5 — Remediation & RCA (1–2 min)

**Remediation Specialist outputs:**

1. **Immediate:** Restart orders-api, kill long queries, increase pool size  
2. **P0 today:** Add index on `orders(created_at, status)`  
3. **P1 this week:** Circuit breaker on DB calls, slow query alerts  

**RCA report** generated → PDF export for postmortem.

---

#### Phase 6 — Post-incident

| Action | IncidentAI feature |
|--------|-------------------|
| Slack update | Investigation complete notification |
| Audit | All actions logged (who approved, when) |
| Replay | Snapshot saved — re-run after index fix to validate |
| Metrics | MTTR recorded on dashboard |

**Result:** MTTR reduced from ~45 min manual investigation to ~10 min assisted investigation.

---

## Level 11 — Production Integration Guide

This section answers: *"How do I plug IncidentAI into a real company?"*

### Integration map

```
┌─────────────────────────────────────────────────────────────────┐
│                    YOUR PRODUCTION ENVIRONMENT                   │
├─────────────────────────────────────────────────────────────────┤
│  PagerDuty / Opsgenie ──webhook──► IncidentAI Backend           │
│  Datadog / Grafana alerts ──webhook──► IncidentAI Backend       │
│  Kubernetes events ──API──► IncidentAI Backend                  │
│                                                                  │
│  Fluent Bit / Filebeat / Vector ──logs──► /api/v1/logs/ingest   │
│  Prometheus / Datadog metrics ──push──► /api/v1/metrics       │
│                                                                  │
│  Slack ──outbound webhook──◄── IncidentAI (alerts, RCA ready)   │
│  Email (SMTP/SES) ◄── IncidentAI                                │
│  SSO (Okta/Azure AD) ──OIDC──► IncidentAI Auth (extend JWT)     │
└─────────────────────────────────────────────────────────────────┘
```

### Step 1 — Deploy IncidentAI

**Option A: Docker Compose (small team / POC)**

```bash
cp .env.example .env
docker compose up -d --build
```

**Option B: Kubernetes (production)**

- Deploy `backend`, `agent-service`, `frontend` as separate Deployments
- Managed PostgreSQL (RDS, Cloud SQL)
- Managed Redis (ElastiCache, Memorystore)
- Ingress with path routing:
  - `/api/v1/*` → backend Service
  - `/api/v2/*` → agent-service Service
  - `/*` → frontend Service

**Option C: Hybrid cloud**

- Backend on ECS/EKS
- Agent service on GPU-enabled nodes or separate auto-scaling group (LLM-heavy)

### Step 2 — Connect alerting → incidents

**PagerDuty webhook example:**

```json
POST https://incidentai.yourcompany.com/api/v1/incidents
Headers:
  X-Tenant-ID: <tenant-uuid>
  Authorization: Bearer <service-token>

Body:
{
  "title": "PD: orders-api high error rate",
  "description": "Triggered by PagerDuty service orders-api",
  "severity": "CRITICAL",
  "status": "OPEN"
}
```

Implement a small **webhook adapter** (Lambda, Spring `@RestController`) that maps PagerDuty/Opsgenie payload → `CreateIncidentRequest`.

**Auto-trigger investigation (recommended for CRITICAL):**

Backend listener on incident create → if severity == CRITICAL → HTTP POST to agent-service `/api/v2/investigations/execute`.

### Step 3 — Connect logs

| Source | Integration pattern |
|--------|---------------------|
| **Kubernetes** | Fluent Bit DaemonSet → HTTP output to `/api/v1/logs/ingest` |
| **AWS CloudWatch** | Subscription filter → Lambda → IncidentAI logs API |
| **ELK stack** | Logstash HTTP output plugin |
| **Datadog** | Log forwarder webhook (batch JSON) |

Ensure logs include: `timestamp`, `serviceName`, `level`, `message`, `traceId`.

### Step 4 — Connect metrics

| Source | Integration pattern |
|--------|---------------------|
| **Prometheus** | Remote write adapter or cron job pushing aggregates |
| **Datadog** | Metrics API pull (agent-service tool fetches via backend) |
| **CloudWatch** | Scheduled Lambda → POST metric points |

Agent investigators need metrics **in the incident time window** (typically ±15–30 min around alert).

### Step 5 — Connect Slack & email

1. Create Slack Incoming Webhook for `#incidents`
2. Configure in UI: **Settings → Integrations → Slack**
3. Set `notifyOn`: CRITICAL, HIGH
4. Configure SMTP (SendGrid, SES, Gmail) for email alerts

### Step 6 — Identity & access (enterprise)

| Requirement | Implementation |
|-------------|----------------|
| SSO | Extend `AuthController` with OIDC (Spring Security OAuth2) |
| RBAC | Assign roles via `/api/v1/rbac` per tenant |
| Multi-tenant | Each customer = tenant; pass `X-Tenant-ID` on all API calls |
| Audit | `@AuditAction` on sensitive endpoints; export to SIEM |

### Step 7 — LLM in production

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini          # cost-effective for structured RCA
LLM_API_KEY=<secret from vault>
LLM_TOKEN_BUDGET=50000         # cap spend per investigation
```

Use **AWS Secrets Manager / HashiCorp Vault** for keys.  
Consider **Ollama** or **Azure OpenAI** for data residency requirements.

### Step 8 — Scale & reliability

| Concern | Approach |
|---------|----------|
| Agent service CPU/LLM latency | Horizontal pod autoscaling on agent-service |
| Long investigations | Async mode + SSE streaming to UI |
| Backend DB load | Read replicas for log/metric queries |
| Redis | Cluster mode for notification pub/sub |
| Idempotency | investigation_id as idempotency key |

### Step 9 — Security checklist

- [ ] TLS everywhere (Ingress / ALB)
- [ ] JWT auth on all APIs (replace dev `permitAll`)
- [ ] Rotate `JWT_SECRET`, Slack webhooks
- [ ] Network policies: agent-service → backend only
- [ ] PII scrubbing in logs before ingest
- [ ] LLM: no raw secrets in prompts (redact in log pipeline)

---

## Level 12 — Security, Tenancy & Governance

### Multi-tenancy

- Header: `X-Tenant-ID` or `X-Tenant-Slug`
- `TenantFilter` sets `TenantContext` (ThreadLocal)
- All queries scoped by `tenant_id`

### RBAC roles

| Role | Can do |
|------|--------|
| TENANT_ADMIN | Manage users, integrations, settings |
| INCIDENT_MANAGER | Create/manage incidents, trigger investigations |
| INVESTIGATOR | Run investigations, view results |
| APPROVER | Approve/reject RCA at human gate |
| VIEWER | Read-only |

### Audit logging

Every sensitive action (create incident, grant role, approve RCA) → `audit_logs` table with user, IP, outcome, duration.

---

## Level 13 — Observability & Operations

| Endpoint | Purpose |
|----------|---------|
| `GET /api/actuator/health` | Backend liveness |
| `GET /api/actuator/prometheus` | Backend metrics |
| `GET :8000/health` | Agent service liveness |
| Prometheus `:9090` | Scrapes both services |
| Grafana `:3000` | Dashboards (admin/admin in dev) |

**What to monitor in production:**

- Investigation duration p95
- LLM token usage / cost per tenant
- Agent failure rate by agent name
- API error rate on `/api/v1/incidents`
- Postgres connection pool saturation

---

## Level 14 — Interview Talking Points & Q&A

### Strong opening (architecture question)

> "I built IncidentAI as a three-tier system: React frontend for the SRE workflow, Spring Boot for durable APIs and enterprise features, and a Python LangGraph service for multi-agent AI. The key design decision is separating deterministic business logic from non-deterministic LLM work, with a human approval gate before remediation."

### Expected questions & answers

**Q: Why multi-agent instead of one big prompt?**  
A: Specialization improves accuracy. Log analysis and metrics analysis use different detectors. Parallel agents reduce latency. Each agent's reasoning is auditable separately.

**Q: How do you prevent hallucinated root causes?**  
A: Deterministic engines produce evidence first; LLM synthesizes with structured output. Confidence scores per phase. Human approval before acting. Reasoning viewer for transparency.

**Q: How does human-in-the-loop work technically?**  
A: LangGraph `interrupt()` at the approval node. Graph checkpoint saved. Resume via `Command(resume={decision})` when approver submits.

**Q: How would you scale this?**  
A: Stateless backend behind load balancer. Agent service scales independently. Redis pub/sub for notifications. PostgreSQL read replicas. Async investigations with SSE.

**Q: What's not production-ready yet?**  
A: Be honest: full JWT auth wiring, nginx v2 proxy in Docker, some backend investigation list stubs, webhook adapters for PagerDuty are integration layers you'd add per customer.

**Q: Why Spring Boot + Python?**  
A: Spring for transactions, security, JPA, enterprise integrations. Python for LangGraph/LangChain ecosystem. Polyglot microservices is standard for AI platforms.

---

## Level 15 — Demo Script (10 Minutes)

| Time | Screen | Say |
|------|--------|-----|
| 0:00 | Dashboard | "Single pane of glass for incident ops — open incidents, severity mix, MTTR." |
| 1:00 | Incidents → New | "Engineer reports CRITICAL: DB Timeout on orders-api." |
| 2:00 | Incidents list | "Severity colors, filters, status workflow — production SaaS UX." |
| 3:00 | Investigations → Load Demo | "Six AI agents investigate in parallel — I'll show the full pipeline." |
| 4:00 | Workflow tab | "Commander triages, three investigators run in parallel, RCA synthesizes." |
| 5:00 | Root Cause tab | "87% confidence, contributing factors, prioritized recommendations." |
| 6:00 | Reasoning tab | "Full observability — every agent step, not a black box." |
| 7:00 | Reports | "Auto-generated RCA — executive summary, impact, export to PDF." |
| 8:00 | Settings | "Dark mode, Slack webhooks, RBAC — enterprise SaaS concerns." |
| 9:00 | Audit Logs | "Immutable audit trail for compliance." |
| 10:00 | Close | "Reduces MTTR by automating investigation while keeping humans in control." |

**Demo tip:** Use **Load Demo** unless you rehearsed live investigation with `LLM_PROVIDER=mock`.

---

## Appendix — Ports, URLs & Key APIs

### Default ports (local dev)

| Service | Port | Base URL |
|---------|------|----------|
| Frontend (Vite) | 5173 | http://localhost:5173 |
| Backend | 8080 or 8081 | http://localhost:8081/api |
| Agent service | 8000 | http://localhost:8000 |
| PostgreSQL | 5432 | localhost:5432/incidentai |
| Redis | 6379 | localhost:6379 |
| Swagger | — | http://localhost:8081/api/swagger-ui.html |
| Agent API docs | — | http://localhost:8000/docs |

### Key API endpoints

**Backend (`/api/v1`)**

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/incidents` | Create incident |
| GET | `/incidents/stats` | Dashboard KPIs |
| POST | `/logs/ingest` | Ingest logs |
| POST | `/metrics/seed` | Demo metric data |
| GET | `/investigations/{id}/timeline` | Investigation timeline |
| GET | `/audit-logs` | Audit search |
| POST | `/integrations/slack` | Slack config |

**Agent service (`/api/v2`)**

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/investigations/execute` | Run full investigation |
| GET | `/investigations/{id}/status` | Poll status |
| POST | `/investigations/{id}/approve` | Human approval |
| GET | `/investigations/{id}/result` | Final result |
| GET | `/reasoning/{id}` | Agent reasoning traces |
| GET | `/confidence/{id}` | Confidence scores |
| POST | `/replay` | Replay investigation |

---

## Quick Reference Card (print / memorize)

```
WHAT:     AI incident response + RCA SaaS
HOW:      LangGraph multi-agent + Spring Boot + React
FLOW:     Alert → Incident → Ingest logs/metrics → AI agents → Human approve → RCA
WHY:      Faster MTTR, explainable AI, audit-ready, enterprise RBAC
INTEGRATE: Webhooks → incidents | Fluent Bit → logs | Prometheus → metrics | Slack → alerts
```

---

*Last updated: June 2026 — IncidentAI v0.4.0*
