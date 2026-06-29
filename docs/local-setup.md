# Local Setup Guide

This guide covers running each IncidentAI service independently for local development.

## Prerequisites

| Tool | Version |
|------|---------|
| Java | 21+ |
| Maven | 3.9+ |
| Node.js | 22+ |
| Python | 3.11+ |
| PostgreSQL | 16+ |
| Redis | 7+ |
| Docker (optional) | 24+ |

---

## 1. Infrastructure (PostgreSQL + Redis)

### Option A: Docker

```bash
cd infra
docker compose up -d postgres redis
```

### Option B: Local Install

Create the database:

```sql
CREATE DATABASE incidentai;
CREATE USER incidentai WITH PASSWORD 'incidentai';
GRANT ALL PRIVILEGES ON DATABASE incidentai TO incidentai;
```

Start Redis:

```bash
redis-server
```

---

## 2. Backend

```bash
cd backend
cp .env.example .env
# Export variables or use your preferred method

mvn spring-boot:run
```

The backend starts at `http://localhost:8080/api`.

Verify:

```bash
curl http://localhost:8080/api/v1/health
```

Swagger UI: http://localhost:8080/api/swagger-ui.html

---

## 3. Agent Service

```bash
cd agent-service
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```

The agent service starts at `http://localhost:8000`.

Verify:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/v1/agents
```

Test investigation execution:

```bash
curl -X POST http://localhost:8000/api/v1/investigations/execute \
  -H "Content-Type: application/json" \
  -d '{
    "investigation_id": "test-1",
    "incident_id": "inc-1",
    "incident_title": "Payment outage",
    "severity": "HIGH"
  }'
```

Run tests:

```bash
pytest
```

---

## 4. Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

The frontend starts at `http://localhost:5173`.

The Vite dev server proxies `/api` requests to `http://localhost:8080`.

---

## 5. Full Stack via Docker Compose

```bash
cd infra
cp .env.example .env
docker compose up -d
```

Wait for all health checks to pass:

```bash
docker compose ps
```

---

## 6. Observability (Optional)

Prometheus and Grafana are included in Docker Compose:

| Service | URL | Credentials |
|---------|-----|-------------|
| Prometheus | http://localhost:9090 | — |
| Grafana | http://localhost:3000 | admin / admin |

---

## Environment Variables

### Backend

| Variable | Default | Description |
|----------|---------|-------------|
| `SERVER_PORT` | `8080` | HTTP port |
| `DATABASE_URL` | `jdbc:postgresql://localhost:5432/incidentai` | JDBC URL |
| `DATABASE_USERNAME` | `incidentai` | DB user |
| `DATABASE_PASSWORD` | `incidentai` | DB password |
| `REDIS_HOST` | `localhost` | Redis host |
| `REDIS_PORT` | `6379` | Redis port |
| `JWT_SECRET` | (change me) | JWT signing secret |
| `AGENT_SERVICE_URL` | `http://localhost:8000` | Agent service URL |

### Agent Service

| Variable | Default | Description |
|----------|---------|-------------|
| `HOST` | `0.0.0.0` | Bind host |
| `PORT` | `8000` | HTTP port |
| `LLM_PROVIDER` | `mock` | LLM provider name |
| `LLM_MODEL` | `mock-gpt-4` | Model identifier |
| `BACKEND_BASE_URL` | `http://localhost:8080/api` | Backend API URL |

### Frontend

| Variable | Default | Description |
|----------|---------|-------------|
| `VITE_API_BASE_URL` | `/api` | Backend API base URL |

---

## Troubleshooting

**Backend fails to start — database connection refused**
Ensure PostgreSQL is running and credentials match your `.env`.

**Flyway migration errors**
Drop and recreate the database if schema conflicts occur during development.

**Frontend API calls fail**
Confirm the backend is running on port 8080 and the Vite proxy is configured.

**Agent service import errors**
Ensure the virtual environment is activated and dependencies are installed.
