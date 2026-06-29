"""
Root Cause Analyzer Agent
─────────────────────────
Node 4 of 6.  Ingests structured findings from the three upstream agents
(incident_analysis, log_analysis, metrics_analysis) and runs the full
Root Cause Analysis Engine.

Responsibilities
----------------
• Extract and weight evidence from:
    – Log findings (anomalies, spikes, repeated errors, timeouts, DB errors)
    – Metric findings (CPU spikes, memory leaks, error spikes, throughput drops,
      latency increases, cross-metric correlations)
    – Incident metadata (type, affected components)
• Score all registered failure-mode hypotheses against the evidence.
• Select the highest-confidence root cause with supporting evidence chain.
• Provide alternative hypotheses for the report.

Structured output
-----------------
``state["root_cause_analysis"]`` is set to ``RootCauseResult.to_state_dict()``:

    {
        "rootCause":              str,           # ← user-spec key
        "confidence":             int,           # 0-100   ← user-spec key
        "evidence":               list[dict],   # ← user-spec key
        "affectedServices":       list[str],    # ← user-spec key

        "root_cause":             str,           # snake_case duplicate
        "confidence_score":       int,
        "confidence_float":       float,
        "contributing_factors":   list[str],
        "alternative_hypotheses": list[dict],
        "hypotheses":             list[dict],
        "scenario":               str,
        "primary_cause":          str,           # backward-compat
        "evidence_chain":         list[str],     # backward-compat
    }

Consumes: ``incident_analysis``, ``log_analysis``, ``metrics_analysis``
Produces: ``root_cause_analysis``
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent
from app.agents.root_cause_analysis.engine import RootCauseEngine
from app.llm.schemas import RootCauseLLMOutput
from app.workflows.state import InvestigationState

_engine = RootCauseEngine()


class RootCauseAnalyzerAgent(BaseAgent):
    name        = "root_cause_analyzer"
    description = (
        "Correlates log + metric findings to determine the most likely root cause, "
        "assigns a 0-100 confidence score, and builds a ranked evidence chain"
    )

    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        title             = state.get("incident_title", "")
        description       = state.get("incident_description", "")
        severity          = state.get("severity", "MEDIUM")
        service_name      = state.get("service_name", "")
        incident_analysis = state.get("incident_analysis") or {}
        log_analysis      = state.get("log_analysis")     or {}
        metrics_analysis  = state.get("metrics_analysis") or {}

        # ── 1. Run the RCA engine (always) ────────────────────────────────────
        has_real_evidence = bool(
            log_analysis.get("findings") or log_analysis.get("error_patterns")
            or metrics_analysis.get("findings") or metrics_analysis.get("anomalies")
        )

        if has_real_evidence:
            result = _engine.analyze(
                incident_analysis    = incident_analysis,
                log_analysis         = log_analysis,
                metrics_analysis     = metrics_analysis,
                incident_title       = title,
                incident_description = description,
                severity             = severity,
                base_service         = service_name,
            )
        else:
            scenario = self._detect_scenario(title, description)
            result   = _engine.mock_analysis(scenario, base_service=service_name, severity=severity)

        # ── 2. LLM structured root-cause analysis ─────────────────────────────
        log_findings   = (log_analysis.get("findings") or [])[:5]
        metric_findings = (metrics_analysis.get("findings") or [])[:5]
        evidence_text = "\n".join(
            f"  [LOG/{f.get('severity','?')}] {f.get('summary', f.get('type',''))}"
            for f in log_findings
        ) + "\n" + "\n".join(
            f"  [METRIC/{f.get('severity','?')}] {f.get('summary', f.get('type',''))}"
            for f in metric_findings
        )
        log_hint    = log_analysis.get("root_cause_hint", "")
        metric_hint = metrics_analysis.get("root_cause_hint", "")
        engine_cause = result.root_cause

        llm_prompt = (
            f"Perform root cause analysis for a {severity} severity incident.\n\n"
            f"Incident: {title}\n"
            f"Service: {service_name}\n"
            f"Affected: {', '.join(incident_analysis.get('affected_components', [])[:4])}\n\n"
            f"Evidence signals:\n{evidence_text or '  (no structured findings)'}\n\n"
            f"Log analysis hint: {log_hint or 'none'}\n"
            f"Metrics analysis hint: {metric_hint or 'none'}\n"
            f"Engine hypothesis: {engine_cause}\n\n"
            f"Synthesise the evidence. Provide: primary root cause, confidence "
            f"(0–100), evidence narrative, contributing factors (ordered), "
            f"alternative hypotheses, and the most critical immediate action."
        )
        llm_result: RootCauseLLMOutput | None = self.llm.generate_structured(
            prompt        = llm_prompt,
            schema        = RootCauseLLMOutput,
            system_prompt = (
                "You are a senior SRE performing root cause analysis. "
                "Synthesise evidence from logs, metrics, and incident metadata "
                "to determine the definitive root cause. Be specific and concise."
            ),
            agent_name    = self.name,
        )

        state_dict = result.to_state_dict()

        # LLM output takes precedence over engine output where available
        if llm_result is not None:
            if llm_result.primary_cause:
                state_dict["rootCause"]   = llm_result.primary_cause
                state_dict["root_cause"]  = llm_result.primary_cause
                state_dict["primary_cause"] = llm_result.primary_cause
            if llm_result.confidence:
                state_dict["confidence"]       = llm_result.confidence
                state_dict["confidence_score"] = llm_result.confidence
                state_dict["confidence_float"] = llm_result.confidence / 100.0
            if llm_result.contributing_factors:
                state_dict["contributing_factors"] = llm_result.contributing_factors
            if llm_result.alternative_hypotheses:
                state_dict["alternative_hypotheses"] = llm_result.alternative_hypotheses
            # Add evidence narrative as a new field
            if llm_result.evidence_narrative:
                state_dict["evidence_narrative"] = llm_result.evidence_narrative
            if llm_result.recommended_immediate_action:
                state_dict["recommended_immediate_action"] = \
                    llm_result.recommended_immediate_action

        # ── 3. Persist to state ───────────────────────────────────────────────
        return {"root_cause_analysis": state_dict}
