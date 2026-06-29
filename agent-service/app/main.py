"""
IncidentAI Agent Service — FastAPI application entry point.
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from app.api.routes import router
from app.api.routes_v2 import router_v2
from app.api.routes_features import router_features
from app.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Starting IncidentAI Agent Service v0.4.0 — LLM provider: %s, debug: %s",
        settings.llm_provider,
        settings.debug,
    )
    yield
    logger.info("Shutting down Agent Service — goodbye")


def create_app() -> FastAPI:
    # Hide docs in production unless debug mode is on
    docs_url  = "/docs"   if settings.debug else None
    redoc_url = "/redoc"  if settings.debug else None

    app = FastAPI(
        title       = settings.app_name,
        version     = "0.4.0",
        description = (
            "LangGraph-based multi-agent orchestration for production incident "
            "root cause analysis.  Supports synchronous execution, SSE streaming, "
            "and progress polling."
        ),
        lifespan    = lifespan,
        docs_url    = docs_url,
        redoc_url   = redoc_url,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    allowed_origins = settings.cors_allowed_origins or [
        "http://localhost:5173",
        "http://localhost:80",
        "http://localhost:3000",
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins     = allowed_origins,
        allow_credentials = True,
        allow_methods     = ["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers     = ["Authorization", "Content-Type", "X-Tenant-ID", "X-Internal-Service"],
        expose_headers    = ["X-Request-ID", "X-Process-Time-Ms"],
    )

    # ── Request ID + timing middleware ────────────────────────────────────────
    @app.middleware("http")
    async def request_id_and_timing(request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        start      = time.monotonic()
        response   = await call_next(request)
        elapsed_ms = round((time.monotonic() - start) * 1000)
        response.headers["X-Request-ID"]       = request_id
        response.headers["X-Process-Time-Ms"]  = str(elapsed_ms)
        return response

    # ── Routers ───────────────────────────────────────────────────────────────
    app.include_router(router,          prefix="/api/v1",  tags=["Agent Service v1"])
    app.include_router(router_v2,                          tags=["Multi-Agent Workflow (v2)"])
    app.include_router(router_features,                    tags=["Advanced Features"])

    # ── Prometheus (internal; mount at /metrics, firewall from public) ────────
    app.mount("/metrics", make_asgi_app())

    # ── Health / readiness ────────────────────────────────────────────────────
    @app.get("/health", tags=["Health"], include_in_schema=False)
    async def health() -> dict:
        return {
            "status":       "UP",
            "service":      "incident-ai-agent-service",
            "version":      "0.4.0",
            "llm_provider": settings.llm_provider,
        }

    @app.get("/ready", tags=["Health"], include_in_schema=False)
    async def readiness() -> dict:
        """Kubernetes readiness probe endpoint."""
        return {"ready": True}

    return app


app = create_app()
