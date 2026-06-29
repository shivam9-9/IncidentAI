"""
Shared synchronous HTTP client for backend API calls.

Agents run inside LangGraph nodes that may be called from a thread pool
(when the graph is invoked via ainvoke).  Using a synchronous httpx.Client
is safe here because each call runs in its own OS thread.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=3.0)


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=settings.backend_base_url,
        timeout=_TIMEOUT,
        headers={"Content-Type": "application/json"},
    )


# ── typed result wrapper ───────────────────────────────────────────────────────

class ToolResult:
    __slots__ = ("success", "data", "error")

    def __init__(self, success: bool, data: Any, error: str = "") -> None:
        self.success = success
        self.data    = data
        self.error   = error

    @classmethod
    def ok(cls, data: Any) -> "ToolResult":
        return cls(True, data)

    @classmethod
    def fail(cls, error: str, fallback: Any = None) -> "ToolResult":
        return cls(False, fallback, error)


# ── helpers ───────────────────────────────────────────────────────────────────

def _get(path: str, params: dict | None = None) -> ToolResult:
    try:
        with _client() as client:
            resp = client.get(path, params=params)
            resp.raise_for_status()
            return ToolResult.ok(resp.json())
    except httpx.HTTPStatusError as e:
        logger.warning("Backend %s → %s", path, e.response.status_code)
        return ToolResult.fail(f"HTTP {e.response.status_code}: {e.response.text[:200]}")
    except Exception as e:  # noqa: BLE001
        logger.warning("Backend call failed %s: %s", path, e)
        return ToolResult.fail(str(e))


# ── public API ────────────────────────────────────────────────────────────────

def fetch_incident(incident_id: str) -> ToolResult:
    return _get(f"/v1/incidents/{incident_id}")


def fetch_logs(
    service_name: str | None = None,
    keyword: str | None = None,
    level: str | None = None,
    size: int = 300,
) -> ToolResult:
    params: dict[str, Any] = {"size": size}
    if service_name: params["serviceName"] = service_name
    if keyword:      params["keyword"]     = keyword
    if level:        params["level"]       = level
    return _get("/v1/logs", params)


def fetch_metric_summary(
    service_name: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> ToolResult:
    params: dict[str, Any] = {}
    if service_name: params["serviceName"] = service_name
    if start:        params["start"]       = start
    if end:          params["end"]         = end
    return _get("/v1/metrics/summary", params)
