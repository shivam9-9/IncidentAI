"""
Log Investigator specialist.

Responsibilities
────────────────
* Reads the commander's broadcast note and any notes from other agents.
* Runs the LogAnalysisEngine to detect anomalies, error spikes, repeated errors,
  timeouts, and database errors.
* Posts ALERT notes to the database_investigator if DB-related errors are found.
* Posts a SUMMARY note to root_cause_specialist with its key findings.
* Writes key patterns to working memory for cross-agent reference.
* Uses LLM to enrich findings with a narrative and contextual observations.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.log_analysis.engine import LogAnalysisEngine
from app.agents.specialists.base_specialist import BaseSpecialist
from app.llm.schemas import LogAnalysisEnrichment
from app.workflows.multi_agent.state import AgentNote, MultiAgentState

logger = logging.getLogger(__name__)

_engine = LogAnalysisEngine()


def _build_log_prompt(state: MultiAgentState, findings_text: str, notes_text: str) -> str:
    return f"""You are a Log Investigator analysing production logs for an incident.

Incident: {state.get("incident_title", "Unknown")}
Severity: {state.get("severity", "UNKNOWN")}
Service:  {state.get("service_name", "Unknown")}

Notes from Incident Commander and other agents:
{notes_text}

Deterministic Log Analysis Findings:
{findings_text}

Provide:
1. A concise error narrative (what the logs tell us about the failure sequence).
2. The error category (e.g. OOM, database timeout, 5xx cascade).
3. The exact time window of the incident as seen in logs.
4. Key error patterns that stand out.
5. Observations about error distribution across services.
"""


class LogInvestigatorAgent(BaseSpecialist):
    name = "log_investigator"

    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        inv_id = state.get("investigation_id", "unknown")
        incident_data = state.get("incident_data") or {}
        log_data = state.get("raw_logs") or incident_data.get("logs") or []

        # ── recall episodic memory ─────────────────────────────────────────
        from app.workflows.multi_agent.memory import agent_memory
        past_episodes = agent_memory.recall_episodes(self.name, limit=3)

        # ── deterministic engine ───────────────────────────────────────────
        scenario = incident_data.get("scenario") or state.get("incident_analysis", {}).get("incident_type", "generic")
        incident_ctx: dict = {
            "service_name":   state.get("service_name", ""),
            "incident_title": state.get("incident_title", ""),
            **incident_data,
        }
        if log_data:
            result = _engine.analyze(log_data, incident_ctx)
        else:
            result = _engine.mock_analysis(scenario, incident_ctx)
        findings = result.findings

        # ── build prompt context ───────────────────────────────────────────
        findings_text = "\n".join(
            f"- [{f.type}] {f.pattern} (severity={f.severity}, count={f.count})"
            for f in findings
        ) or "No significant log patterns detected."

        notes_text = self._notes_summary(notes)
        if past_episodes:
            past_text = "; ".join(
                ep.get("incident_type", "?") for ep in past_episodes
            )
            notes_text += f"\n\nPast similar incidents recalled: {past_text}"

        # ── LLM enrichment ─────────────────────────────────────────────────
        enrichment: LogAnalysisEnrichment | None = None
        if self.llm and findings:
            try:
                enrichment = self.llm.generate_structured(
                    prompt=_build_log_prompt(state, findings_text, notes_text),
                    schema=LogAnalysisEnrichment,
                    system_prompt="You are an expert SRE analysing production logs.",
                )
            except Exception as exc:
                logger.warning("[log_investigator] LLM enrichment failed: %s", exc)

        # ── build log_analysis dict ────────────────────────────────────────
        log_analysis = result.to_state_dict() if hasattr(result, "to_state_dict") else (
            result.to_dict() if hasattr(result, "to_dict") else {
                "findings": [f.model_dump() for f in findings],
                "summary": result.summary if hasattr(result, "summary") else "",
                "scenario": scenario,
            }
        )

        if enrichment:
            log_analysis["error_narrative"]  = enrichment.error_narrative
            log_analysis["error_category"]   = enrichment.error_category
            log_analysis["incident_window"]  = enrichment.incident_window
            log_analysis["key_patterns"]     = enrichment.key_patterns
            log_analysis["service_distribution"] = enrichment.service_distribution

        # ── inter-agent notes ─────────────────────────────────────────────
        new_notes: list[AgentNote] = []

        # Alert database_investigator if DB errors found
        db_findings = [
            f for f in findings
            if getattr(f, "type", "") in ("database_error", "timeout")
        ]
        if db_findings:
            new_notes.append(self._post_note(
                from_agent=self.name,
                to_agent="database_investigator",
                content=(
                    f"Log analysis found {len(db_findings)} database-related patterns "
                    f"including: {', '.join(f.pattern for f in db_findings[:3])}. "
                    "Prioritise DB connection pool and slow query investigation."
                ),
                note_type="ALERT",
                priority="HIGH",
                metadata={"db_finding_count": len(db_findings)},
            ))

        # Post summary to root_cause_specialist
        summary_content = (
            enrichment.error_narrative if enrichment
            else (result.summary if hasattr(result, "summary") else findings_text[:200])
        )
        new_notes.append(self._post_note(
            from_agent=self.name,
            to_agent="root_cause_specialist",
            content=f"Log Investigation Summary: {summary_content}",
            note_type="SUMMARY",
            priority="HIGH",
            metadata={
                "finding_count": len(findings),
                "db_findings": len(db_findings),
                "error_category": enrichment.error_category if enrichment else "unknown",
            },
        ))

        # ── working memory update ─────────────────────────────────────────
        memory_update = {
            "key_patterns": [f.pattern for f in findings[:5]],
            "db_findings_count": len(db_findings),
            "error_category": enrichment.error_category if enrichment else "unknown",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        # ── agent finding ─────────────────────────────────────────────────
        confidence = min(0.95, 0.5 + len(findings) * 0.08)
        finding = self._make_finding(
            agent_name=self.name,
            finding=summary_content[:200],
            confidence=confidence,
            reasoning=f"{len(findings)} log patterns detected",
        )

        # Save episode
        from app.workflows.multi_agent.memory import agent_memory as mem
        mem.save_episode(self.name, {
            "incident_type": scenario,
            "finding_count": len(findings),
            "db_findings": len(db_findings),
        })

        return {
            "log_analysis":  log_analysis,
            "agent_notes":   new_notes,
            "findings":      [finding],
            "_memory_update": memory_update,
        }


# singleton
log_investigator = LogInvestigatorAgent()
