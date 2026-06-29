# IncidentAI API Reference

Base URL: `http://localhost:8080/api`

Swagger UI: `http://localhost:8080/api/swagger-ui.html`

OpenAPI JSON: `http://localhost:8080/api/v3/api-docs`

> **Note:** All business endpoints return `501 Not Implemented` until business logic is added. Health endpoints are functional.

---

## Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/auth/register` | Register a new user |
| `POST` | `/v1/auth/login` | Authenticate and obtain JWT |
| `GET` | `/v1/auth/me?email={email}` | Get current user profile |

### Register Request

```json
{
  "email": "engineer@example.com",
  "password": "securepassword123",
  "role": "ENGINEER"
}
```

### Auth Response

```json
{
  "accessToken": "eyJ...",
  "tokenType": "Bearer",
  "expiresIn": 86400000,
  "user": {
    "id": "uuid",
    "email": "engineer@example.com",
    "role": "ENGINEER",
    "createdAt": "2026-06-28T12:00:00Z"
  }
}
```

---

## Incidents

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/incidents` | Create incident |
| `GET` | `/v1/incidents` | List incidents (paginated) |
| `GET` | `/v1/incidents/{id}` | Get incident by ID |
| `PUT` | `/v1/incidents/{id}` | Update incident |
| `DELETE` | `/v1/incidents/{id}` | Delete incident |

**Query params (list):** `page`, `size`, `status`, `severity`

---

## Logs

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/logs` | Ingest log entry |
| `GET` | `/v1/logs` | Search logs |
| `GET` | `/v1/logs/{id}` | Get log entry by ID |

**Query params (search):** `page`, `size`, `serviceName`, `level`, `traceId`, `start`, `end`

---

## Metrics

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/metrics` | Ingest metric data point |
| `GET` | `/v1/metrics` | Query metrics |
| `GET` | `/v1/metrics/{id}` | Get metric by ID |

**Query params (query):** `page`, `size`, `serviceName`, `metricType`, `start`, `end`

---

## Investigations

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/investigations` | Start investigation |
| `GET` | `/v1/investigations` | List investigations |
| `GET` | `/v1/investigations/{id}` | Get investigation |
| `GET` | `/v1/investigations/incident/{incidentId}` | List by incident |
| `POST` | `/v1/investigations/{id}/cancel` | Cancel investigation |
| `GET` | `/v1/investigations/{id}/findings` | Get agent findings |
| `GET` | `/v1/investigations/{id}/recommendations` | Get recommendations |

---

## RCA Reports

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/v1/reports` | List reports |
| `GET` | `/v1/reports/{id}` | Get report by ID |
| `GET` | `/v1/reports/investigation/{investigationId}` | Get report by investigation |

---

## Notifications

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/notifications` | Send notification |

---

## Health & Monitoring

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/v1/health` | Application health |
| `GET` | `/actuator/health` | Spring Actuator health |
| `GET` | `/actuator/prometheus` | Prometheus metrics |

---

## Agent Service API

Base URL: `http://localhost:8000`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Service health |
| `GET` | `/metrics` | Prometheus metrics |
| `POST` | `/api/v1/investigations/execute` | Execute investigation workflow |
| `GET` | `/api/v1/agents` | List registered agents |
| `GET` | `/api/v1/workflows/investigation` | Get workflow definition |

### Execute Investigation Request

```json
{
  "investigation_id": "uuid",
  "incident_id": "uuid",
  "incident_title": "Payment service outage",
  "incident_description": "Elevated error rates in payment processing",
  "severity": "HIGH"
}
```

---

## Error Response Format

```json
{
  "status": 501,
  "error": "Not Implemented",
  "message": "Incident creation not yet implemented",
  "path": "/api/v1/incidents",
  "timestamp": "2026-06-28T12:00:00Z"
}
```

## Authentication

Protected endpoints require:

```
Authorization: Bearer <access_token>
```

Public endpoints: `/v1/auth/**`, `/v1/health`, `/actuator/**`, `/swagger-ui/**`, `/v3/api-docs/**`
