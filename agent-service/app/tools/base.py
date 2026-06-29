"""
Tool registry — concrete tool implementations that agents can call.
Each tool wraps an HTTP backend call with a graceful mock fallback.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.tools.http_client import ToolResult, fetch_incident, fetch_logs, fetch_metric_summary


class BaseTool(ABC):
    name: str = "base_tool"
    description: str = ""

    @abstractmethod
    def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the tool and return a ToolResult."""


class FetchIncidentTool(BaseTool):
    name        = "fetch_incident"
    description = "Fetch incident details from the backend API"

    def execute(self, **kwargs: Any) -> ToolResult:
        incident_id = kwargs.get("incident_id", "")
        if not incident_id:
            return ToolResult.fail("incident_id is required", fallback={})
        return fetch_incident(incident_id)


class FetchLogsTool(BaseTool):
    name        = "fetch_logs"
    description = "Fetch recent log entries for a service"

    def execute(self, **kwargs: Any) -> ToolResult:
        return fetch_logs(
            service_name=kwargs.get("service_name"),
            keyword=kwargs.get("keyword"),
            level=kwargs.get("level"),
            size=kwargs.get("size", 300),
        )


class FetchMetricSummaryTool(BaseTool):
    name        = "fetch_metric_summary"
    description = "Fetch aggregated metric statistics for a service"

    def execute(self, **kwargs: Any) -> ToolResult:
        return fetch_metric_summary(
            service_name=kwargs.get("service_name"),
            start=kwargs.get("start"),
            end=kwargs.get("end"),
        )


# ── registry ──────────────────────────────────────────────────────────────────

TOOL_REGISTRY: dict[str, BaseTool] = {
    FetchIncidentTool.name:       FetchIncidentTool(),
    FetchLogsTool.name:           FetchLogsTool(),
    FetchMetricSummaryTool.name:  FetchMetricSummaryTool(),
}
