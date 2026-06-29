"""
Incident Analyzer Agent
───────────────────────
Node 1 of 6.  Fetches the incident record from the backend API, then
performs contextual analysis to understand the incident's scope, type,
and likely affected components.

LLM integration
---------------
Calls ``generate_structured(prompt, IncidentClassification)`` to get a
structured classification from the LLM.  When the LLM is available, its
output replaces the keyword-lookup ``_SCENARIO_META`` table for higher
context fidelity.  On LLM failure (or when using mock provider), the
deterministic fallback is used transparently.

Produces: ``incident_analysis``, ``incident_data``
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent
from app.llm.schemas import IncidentClassification
from app.tools.base import TOOL_REGISTRY
from app.workflows.state import IncidentAnalysisOutput, InvestigationState

# ── deterministic fallback metadata ──────────────────────────────────────────

_SCENARIO_META: dict[str, dict[str, Any]] = {
    "database": {
        "incident_type": "database_failure",
        "affected_components": ["database", "connection-pool", "query-layer"],
        "severity_note": "Database failures cascade quickly to all dependent services.",
    },
    "memory": {
        "incident_type": "resource_exhaustion",
        "affected_components": ["jvm-heap", "memory-manager", "gc-subsystem"],
        "severity_note": "Memory pressure degrades performance before causing OOM kills.",
    },
    "cpu": {
        "incident_type": "cpu_saturation",
        "affected_components": ["compute-layer", "worker-threads", "scheduler"],
        "severity_note": "CPU saturation increases request latency non-linearly.",
    },
    "network": {
        "incident_type": "network_degradation",
        "affected_components": ["load-balancer", "service-mesh", "upstream-api"],
        "severity_note": "Network issues manifest as timeouts and connection resets.",
    },
    "deployment": {
        "incident_type": "bad_deployment",
        "affected_components": ["deployment-pipeline", "runtime", "config-service"],
        "severity_note": "Deployment-related incidents often require rollback as fastest mitigation.",
    },
    "payment": {
        "incident_type": "business_critical_service_degradation",
        "affected_components": ["payment-service", "transaction-processor", "fraud-checker"],
        "severity_note": "Payment service issues directly impact revenue and user trust.",
    },
    "auth": {
        "incident_type": "authentication_failure",
        "affected_components": ["auth-service", "token-store", "session-manager"],
        "severity_note": "Auth failures lock out all users — time-to-resolution is critical.",
    },
    "disk": {
        "incident_type": "storage_exhaustion",
        "affected_components": ["persistent-volume", "log-writer", "data-store"],
        "severity_note": "Disk exhaustion causes silent write failures before crashing the service.",
    },
    "service_degradation": {
        "incident_type": "service_degradation",
        "affected_components": ["application-layer", "api-gateway", "downstream-dependencies"],
        "severity_note": "General degradation; cross-service analysis needed to narrow root cause.",
    },
}

_SEVERITY_CONFIDENCE: dict[str, float] = {
    "CRITICAL": 0.91, "HIGH": 0.85, "MEDIUM": 0.78, "LOW": 0.71,
}


class IncidentAnalyzerAgent(BaseAgent):
    name        = "incident_analyzer"
    description = "Fetches the incident record and analyses its scope, type, and affected components"

    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        incident_id  = state.get("incident_id", "")
        title        = state.get("incident_title", "Untitled Incident")
        description  = state.get("incident_description", "")
        severity     = state.get("severity", "MEDIUM").upper()
        service_name = state.get("service_name", "")

        # ── 1. Fetch incident from backend ────────────────────────────────────
        tool        = TOOL_REGISTRY["fetch_incident"]
        tool_result = tool.execute(incident_id=incident_id)
        incident_data: dict[str, Any] = tool_result.data if tool_result.success else {}

        if incident_data:
            title        = incident_data.get("title",       title)
            description  = incident_data.get("description", description)
            severity     = incident_data.get("severity",    severity).upper()
            service_name = service_name or incident_data.get("serviceName", "")

        # ── 2. LLM structured classification ──────────────────────────────────
        prompt = (
            f"Analyse this production incident and classify it.\n\n"
            f"Title: {title}\n"
            f"Severity: {severity}\n"
            f"Service: {service_name or 'unknown'}\n"
            f"Description: {description or 'Not provided.'}\n\n"
            f"Provide: incident type, affected components, severity assessment, "
            f"root cause hypothesis, initial timeline estimate, confidence (0–1), "
            f"and a 2–3 sentence executive summary."
        )
        llm_result: IncidentClassification | None = self.llm.generate_structured(
            prompt        = prompt,
            schema        = IncidentClassification,
            system_prompt = (
                "You are a senior SRE classifying a production incident. "
                "Base your analysis solely on the provided incident metadata."
            ),
            agent_name    = self.name,
        )

        # ── 3. Build analysis (LLM-first, deterministic fallback) ─────────────
        scenario   = self._detect_scenario(title, description)
        meta       = _SCENARIO_META.get(scenario, _SCENARIO_META["service_degradation"])
        base_conf  = _SEVERITY_CONFIDENCE.get(severity, 0.80)

        if llm_result is not None:
            # Use LLM classification
            components = llm_result.affected_components or meta["affected_components"]
            if service_name and service_name not in components:
                components = [service_name] + components

            summary = llm_result.summary or (
                f"Incident '{title}' classified as '{llm_result.incident_type}' "
                f"(severity={severity}). {llm_result.severity_assessment}"
            )
            analysis: IncidentAnalysisOutput = {
                "summary":             summary,
                "incident_type":       llm_result.incident_type,
                "affected_components": components[:6],
                "severity_assessment": llm_result.severity_assessment,
                "initial_timeline":    llm_result.initial_timeline,
                "confidence":          llm_result.confidence,
            }
        else:
            # Deterministic fallback
            components = list(meta["affected_components"])
            if service_name and service_name not in components:
                components.insert(0, service_name)
            analysis = {
                "summary": (
                    f"Incident '{title}' classified as '{meta['incident_type']}' "
                    f"(severity={severity}). "
                    f"Primary affected components: {', '.join(components[:3])}. "
                    f"{meta['severity_note']}"
                ),
                "incident_type":       meta["incident_type"],
                "affected_components": components,
                "severity_assessment": f"{severity} — {meta['severity_note']}",
                "initial_timeline":    "Incident detected within the last 60 minutes.",
                "confidence":          base_conf,
            }

        return {
            "incident_data":     incident_data,
            "incident_analysis": analysis,
            "service_name":      service_name or components[0],
        }
