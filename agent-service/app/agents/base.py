"""
BaseAgent — abstract base class for all investigation agents.

Every concrete agent:
  1. Implements ``_execute(state)`` with its core logic.
  2. Calls ``self.llm.generate(prompt)`` to simulate LLM involvement.
  3. Returns a *partial* InvestigationState dict (only the fields it writes).
  4. Never raises — errors are captured into the ``errors`` accumulator.

The public ``run(state)`` wrapper handles timing, error capture, and finding
creation so subclasses only need to focus on domain logic.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from app.llm.provider import get_llm_client
from app.workflows.state import AgentError, AgentFinding, InvestigationState


class BaseAgent(ABC):
    """Abstract base for all LangGraph investigation agents."""

    name: str = "base_agent"
    description: str = ""

    def __init__(self) -> None:
        # Accepts any client that exposes generate() and generate_structured()
        self.llm = get_llm_client()

    # ── public interface (called by workflow) ──────────────────────────────────

    def run(self, state: InvestigationState) -> dict[str, Any]:
        """
        Node function for LangGraph.  Returns a *partial* state dict that
        LangGraph merges into the global state.
        """
        start_ms = time.monotonic_ns() // 1_000_000
        now_iso  = datetime.now(timezone.utc).isoformat()
        try:
            result = self._execute(state)
            duration_ms = (time.monotonic_ns() // 1_000_000) - start_ms

            # Inject timing into the analysis dict (first dict value found)
            for key, val in result.items():
                if isinstance(val, dict) and key.endswith("_analysis") or key == "rca_report":
                    val["duration_ms"] = duration_ms
                    break

            finding: AgentFinding = {
                "agent_name":       self.name,
                "finding":          self._summarise_finding(result),
                "confidence_score": self._confidence(result),
                "reasoning":        self._reasoning(result),
                "timestamp":        now_iso,
                "duration_ms":      duration_ms,
            }
            completed = list(state.get("completed_agents") or []) + [self.name]
            return {
                **result,
                "findings":          [finding],          # reducer: operator.add
                "current_agent":     self.name,
                "completed_agents":  completed,
            }

        except Exception as exc:  # noqa: BLE001
            duration_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            error: AgentError = {
                "agent_name": self.name,
                "error":      f"{type(exc).__name__}: {exc}",
                "timestamp":  now_iso,
            }
            finding: AgentFinding = {
                "agent_name":       self.name,
                "finding":          f"Agent failed: {exc}",
                "confidence_score": 0.0,
                "reasoning":        "Agent raised an unhandled exception.",
                "timestamp":        now_iso,
                "duration_ms":      duration_ms,
            }
            completed = list(state.get("completed_agents") or []) + [self.name]
            return {
                "errors":           [error],             # reducer: operator.add
                "findings":         [finding],
                "current_agent":    self.name,
                "completed_agents": completed,
            }

    # ── to implement ──────────────────────────────────────────────────────────

    @abstractmethod
    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        """Core agent logic.  Return a partial InvestigationState dict."""

    # ── helpers ───────────────────────────────────────────────────────────────

    def _summarise_finding(self, result: dict[str, Any]) -> str:
        for key in ("incident_analysis", "log_analysis", "metrics_analysis",
                    "root_cause_analysis", "rca_report"):
            if key in result and isinstance(result[key], dict):
                return result[key].get("summary", "No summary.")
        if "recommendations" in result:
            recs = result["recommendations"]
            return f"Generated {len(recs)} prioritised recommendations."
        return "Agent completed."

    def _confidence(self, result: dict[str, Any]) -> float:
        for key in ("incident_analysis", "log_analysis", "metrics_analysis",
                    "root_cause_analysis"):
            if key in result and isinstance(result[key], dict):
                raw = float(result[key].get("confidence", 0.85))
                # root_cause_analysis stores confidence as 0-100 integer; normalise
                return raw / 100.0 if raw > 1.0 else raw
        return 0.85

    def _reasoning(self, result: dict[str, Any]) -> str:
        for key in ("incident_analysis", "log_analysis", "metrics_analysis",
                    "root_cause_analysis"):
            if key in result and isinstance(result[key], dict):
                factors = result[key].get("contributing_factors") or \
                          result[key].get("error_patterns") or \
                          result[key].get("anomalies") or []
                if factors:
                    return "; ".join(str(f) for f in factors[:3])
        return "See structured analysis for details."

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _detect_scenario(title: str, description: str = "") -> str:
        """Classify the incident into a scenario type for mock-output selection."""
        text = (title + " " + description).lower()
        # More specific checks first to avoid false positives
        if any(k in text for k in ("payment", "transaction", "billing", "checkout")):
            return "payment"
        if any(k in text for k in ("auth", "login", "token", "jwt", "session", "401", "403")):
            return "auth"
        if any(k in text for k in ("database", "db", "postgres", "mysql", "connection pool")):
            return "database"
        if any(k in text for k in ("memory", "oom", "heap", "ram", "out of memory")):
            return "memory"
        if any(k in text for k in ("cpu", "compute", "processing", "high load")):
            return "cpu"
        if any(k in text for k in ("deploy", "release", "rollout", "upgrade", "migration")):
            return "deployment"
        if any(k in text for k in ("disk", "storage", "volume", "space")):
            return "disk"
        if any(k in text for k in ("network", "timeout", "unreachable", "refused", "latency")):
            return "network"
        return "service_degradation"
