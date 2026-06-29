"""
Log Analyzer Agent
──────────────────
Node 2 of 6.  Responsible for fetching log data and running the full
detection engine against it.

Responsibilities
----------------
• Fetch recent log entries for the affected service from the backend API.
• Run all five detectors via ``LogAnalysisEngine.analyze()``:
    – Anomaly detection       (elevated error rate, service concentration, novel errors, HTTP 5xx)
    – Spike detection         (error-rate burst per time window, response-time spike, volume spike)
    – Repeated error detection(high-frequency identical/similar messages)
    – Timeout pattern detection (HikariCP, SocketTimeout, ETIMEDOUT, 504, …)
    – Database error detection(PSQLException, deadlock, pool exhaustion, …)
• Fall back to ``mock_analysis()`` when no real logs are available.

Structured output
-----------------
``state["log_analysis"]`` is set to ``LogAnalysisResult.to_state_dict()``:
    {
        "findings":   [<LogFinding dicts>],   # ← primary contract
        "confidence": float,
        "summary":    str,
        "log_findings":  [<same as findings>],
        "anomaly_count": int,
        "spike_count":   int,
        ...
    }

Consumes: ``service_name``, ``incident_analysis``, ``incident_title``, ``incident_description``
Produces: ``log_analysis``, ``raw_logs``
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent
from app.agents.log_analysis.engine import LogAnalysisEngine
from app.llm.schemas import LogAnalysisEnrichment
from app.tools.base import TOOL_REGISTRY
from app.workflows.state import InvestigationState

_engine = LogAnalysisEngine()


class LogAnalyzerAgent(BaseAgent):
    name        = "log_analyzer"
    description = (
        "Fetches log entries and runs 5 detectors: anomalies, spikes, "
        "repeated errors, timeout patterns, database errors"
    )

    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        service_name      = state.get("service_name", "")
        incident_title    = state.get("incident_title", "")
        incident_desc     = state.get("incident_description", "")
        incident_analysis = state.get("incident_analysis") or {}
        severity          = state.get("severity", "MEDIUM")

        # ── 1. Fetch logs from backend ────────────────────────────────────────
        tool        = TOOL_REGISTRY["fetch_logs"]
        tool_result = tool.execute(service_name=service_name, size=500)

        raw_logs: list[dict[str, Any]] = []

        if tool_result.success:
            payload = tool_result.data or {}
            # Backend returns paginated {content: [...], ...} or a plain list
            if isinstance(payload, dict):
                raw_logs = payload.get("content", [])
            elif isinstance(payload, list):
                raw_logs = payload

        # Also fetch ERROR-only logs to enrich detection
        if not raw_logs:
            err_result = tool.execute(
                service_name=service_name, level="ERROR", size=300
            )
            if err_result.success:
                payload = err_result.data or {}
                if isinstance(payload, dict):
                    raw_logs = payload.get("content", [])
                elif isinstance(payload, list):
                    raw_logs = payload

        # ── 2. Run detection engine first ─────────────────────────────────────
        incident_ctx: dict[str, Any] = {
            "service_name":   service_name,
            "incident_title": incident_title,
            **incident_analysis,
        }

        if raw_logs:
            result = _engine.analyze(raw_logs, incident_ctx)
        else:
            scenario = self._detect_scenario(incident_title, incident_desc)
            result   = _engine.mock_analysis(scenario, incident_ctx)

        # ── 3. Merge affected services from incident analysis ─────────────────
        affected_from_incident = incident_analysis.get("affected_components", [])
        if affected_from_incident:
            merged = list(dict.fromkeys(
                result.anomalous_services + affected_from_incident
            ))
            result = result.model_copy(update={"anomalous_services": merged[:8]})

        # ── 4. LLM enrichment — narrative + pattern context ───────────────────
        top_findings = result.findings[:5]
        findings_text = "\n".join(
            f"  • [{f.severity}] {f.pattern}" for f in top_findings
        ) or "  • No findings detected."

        llm_prompt = (
            f"Provide narrative enrichment for log analysis findings.\n\n"
            f"Incident: {incident_title} (severity={severity})\n"
            f"Service: {service_name}\n"
            f"Logs analysed: {len(raw_logs)}\n"
            f"Engine findings:\n{findings_text}\n"
            f"Error rate: {result.error_rate_pct:.1f}%\n\n"
            f"Describe the error narrative, key patterns, anomalous services, "
            f"business impact, and any root-cause hint from the log signals."
        )
        llm_result: LogAnalysisEnrichment | None = self.llm.generate_structured(
            prompt        = llm_prompt,
            schema        = LogAnalysisEnrichment,
            system_prompt = (
                "You are a log analysis expert performing production incident triage. "
                "Explain the significance of the detected log patterns in operational terms."
            ),
            agent_name    = self.name,
        )

        state_dict = result.to_state_dict()

        # Merge LLM narrative into the analysis output
        if llm_result is not None:
            # LLM narrative replaces the engine's terse summary
            enriched_summary = llm_result.error_narrative
            if enriched_summary:
                state_dict["summary"] = enriched_summary
            # Add LLM-identified anomalous services (dedup with engine's list)
            if llm_result.anomalous_services:
                existing = state_dict.get("anomalous_services", [])
                merged_svcs = list(dict.fromkeys(existing + llm_result.anomalous_services))
                state_dict["anomalous_services"] = merged_svcs[:10]
            # Store enrichment fields
            state_dict["key_patterns"]   = llm_result.key_patterns
            state_dict["business_impact"] = llm_result.business_impact
            if llm_result.root_cause_hint:
                state_dict["root_cause_hint"] = llm_result.root_cause_hint

        # ── 5. Persist to state ───────────────────────────────────────────────
        return {
            "raw_logs":    raw_logs[:50],   # cap state size (50 entries)
            "log_analysis": state_dict,
        }
