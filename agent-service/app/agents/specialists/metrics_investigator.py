"""
Metrics Investigator specialist.

Responsibilities
────────────────
* Runs MetricsAnalysisEngine: CPU spikes, memory leaks, error spikes,
  throughput drops, latency increases.
* Cross-correlates multi-metric patterns (CPU saturation, GC pressure, etc.).
* Reads notes from log_investigator to focus on relevant time windows.
* Posts ALERT notes to root_cause_specialist if critical patterns found.
* Uses LLM to generate a performance narrative and bottleneck assessment.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.metrics_analysis.engine import MetricsAnalysisEngine
from app.agents.specialists.base_specialist import BaseSpecialist
from app.llm.schemas import MetricsAnalysisEnrichment
from app.workflows.multi_agent.state import AgentNote, MultiAgentState

logger = logging.getLogger(__name__)

_engine = MetricsAnalysisEngine()


def _build_metrics_prompt(
    state: MultiAgentState, findings_text: str, notes_text: str
) -> str:
    return f"""You are a Metrics Investigator analysing performance telemetry for an incident.

Incident: {state.get("incident_title", "Unknown")}
Severity: {state.get("severity", "UNKNOWN")}
Service:  {state.get("service_name", "Unknown")}

Notes from other investigators:
{notes_text}

Deterministic Metrics Analysis Findings:
{findings_text}

Provide:
1. A performance narrative describing the cascade of metric degradation.
2. An assessment of the primary bottleneck (CPU | memory | network | I/O | DB).
3. Correlation insights — how metrics relate to each other during this event.
"""


class MetricsInvestigatorAgent(BaseSpecialist):
    name = "metrics_investigator"

    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        incident_data = state.get("incident_data") or {}
        metrics_data = state.get("raw_metrics") or incident_data.get("metrics") or []

        scenario = incident_data.get("scenario") or state.get("incident_analysis", {}).get("incident_type", "generic")
        incident_ctx: dict = {
            "service_name":   state.get("service_name", ""),
            "incident_title": state.get("incident_title", ""),
            **incident_data,
        }
        if metrics_data:
            result = _engine.analyze(metrics_data, incident_ctx)
        else:
            result = _engine.mock_analysis(scenario, incident_ctx)
        findings = result.findings
        correlations = result.correlations if hasattr(result, "correlations") else []

        # ── build prompt context ───────────────────────────────────────────
        findings_text = "\n".join(
            f"- [{f.metric_name}] {f.summary} (severity={f.severity}, "
            f"change={f.change_pct:.1f}%)"
            for f in findings
        ) or "No significant metric anomalies detected."

        if correlations:
            def _corr_str(c):
                if isinstance(c, dict):
                    return f"- [{c.get('type', '?')}] {c.get('description', c.get('summary', ''))}"
                return f"- [{getattr(c, 'type', '?')}] {getattr(c, 'summary', getattr(c, 'description', ''))}"
            corr_text = "\n".join(_corr_str(c) for c in correlations)
            findings_text += f"\n\nCross-metric correlations:\n{corr_text}"

        notes_text = self._notes_summary(notes)

        # ── LLM enrichment ─────────────────────────────────────────────────
        enrichment: MetricsAnalysisEnrichment | None = None
        if self.llm and findings:
            try:
                enrichment = self.llm.generate_structured(
                    prompt=_build_metrics_prompt(state, findings_text, notes_text),
                    schema=MetricsAnalysisEnrichment,
                    system_prompt="You are an expert SRE analysing production metrics.",
                )
            except Exception as exc:
                logger.warning("[metrics_investigator] LLM enrichment failed: %s", exc)

        # ── build metrics_analysis dict ────────────────────────────────────
        metrics_analysis = result.to_state_dict() if hasattr(result, "to_state_dict") else (
            result.to_dict() if hasattr(result, "to_dict") else {
                "findings": [f.model_dump() for f in findings],
                "correlations": correlations,
                "scenario": scenario,
            }
        )

        if enrichment:
            metrics_analysis["performance_narrative"] = enrichment.performance_narrative
            metrics_analysis["bottleneck_assessment"] = enrichment.bottleneck_assessment
            metrics_analysis["correlation_insights"]  = enrichment.correlation_insights

        # ── inter-agent notes ─────────────────────────────────────────────
        new_notes: list[AgentNote] = []

        critical_findings = [f for f in findings if f.severity == "CRITICAL"]
        if critical_findings:
            new_notes.append(self._post_note(
                from_agent=self.name,
                to_agent="root_cause_specialist",
                content=(
                    f"CRITICAL metrics anomalies detected: "
                    f"{', '.join(f.description[:60] for f in critical_findings[:3])}."
                ),
                note_type="ALERT",
                priority="HIGH",
                metadata={"critical_count": len(critical_findings)},
            ))

        # Summary to root_cause_specialist
        summary: str = (
            enrichment.performance_narrative if enrichment
            else getattr(result, "summary", findings_text[:200])
        )
        new_notes.append(self._post_note(
            from_agent=self.name,
            to_agent="root_cause_specialist",
            content=f"Metrics Investigation Summary: {summary}",
            note_type="SUMMARY",
            priority="HIGH" if critical_findings else "MEDIUM",
            metadata={
                "finding_count": len(findings),
                "critical_count": len(critical_findings),
                "bottleneck": enrichment.bottleneck_assessment if enrichment else "unknown",
            },
        ))

        # ── working memory ─────────────────────────────────────────────────
        memory_update = {
            "bottleneck": enrichment.bottleneck_assessment if enrichment else "unknown",
            "critical_findings": len(critical_findings),
            "finding_count": len(findings),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        confidence = min(0.95, 0.5 + len(findings) * 0.08)
        finding = self._make_finding(
            agent_name=self.name,
            finding=summary[:200],
            confidence=confidence,
            reasoning=f"{len(findings)} metric anomalies, {len(correlations)} correlations",
        )

        from app.workflows.multi_agent.memory import agent_memory
        agent_memory.save_episode(self.name, {
            "scenario": scenario,
            "finding_count": len(findings),
            "critical_count": len(critical_findings),
        })

        return {
            "metrics_analysis": metrics_analysis,
            "agent_notes":      new_notes,
            "findings":         [finding],
            "_memory_update":   memory_update,
        }


# singleton
metrics_investigator = MetricsInvestigatorAgent()
