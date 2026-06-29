# ── Stage 1: dependency install ───────────────────────────────────────────────
FROM python:3.12-slim AS deps
WORKDIR /app

# System packages
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies into a prefix directory (portable layer)
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: runtime ─────────────────────────────────────────────────────────
FROM python:3.12-slim
LABEL org.opencontainers.image.title="IncidentAI Agent Service"
LABEL org.opencontainers.image.description="LangGraph-based AI investigation agents"

WORKDIR /app

# wget for health checks
RUN apt-get update \
    && apt-get install -y --no-install-recommends wget \
    && rm -rf /var/lib/apt/lists/*

# Non-root user
RUN groupadd -r agent && useradd -r -g agent agent

# Copy installed packages from deps stage
COPY --from=deps /install /usr/local

# Copy application source
COPY --chown=agent:agent app ./app
COPY --chown=agent:agent run.py .

USER agent

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=10s --start-period=30s --retries=5 \
  CMD wget -qO- http://localhost:8000/health || exit 1

CMD ["python", "run.py"]
