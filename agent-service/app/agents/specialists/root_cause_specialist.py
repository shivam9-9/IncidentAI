"""
Root Cause Specialist — synthesises all investigator findings into a root cause.

Responsibilities
────────────────
* Reads all agent_notes (especially SUMMARY and FINDING notes from investigators).
* Incorporates db_analysis from the Database Investigator (if present).
* Runs the RootCauseEngine for correlating all evidence.
* Uses LLM (RootCauseLLMOutput) to produce the final root cause statement.
* Posts a HANDOFF note to the remediation_specialist summarising the root cause.
* Writes its conclusion to episodic memory.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.root_cause_analysis.engine import RootCauseEngine
from app.agents.specialists.base_specialist import BaseSpecialist
from app.llm.schemas import RootCauseLLMOutput
from app.workflows.multi_agent.state import AgentNote, MultiAgentState

logger = logging.getLogger(__name__)

_engine = RootCauseEngine()


def _build_rca_prompt(
    state: MultiAgentState,
    notes_text: str,
    engine_result: dict,
) -> str:
    log_summary     = (state.get("log_analysis") or {}).get("summary", "")
    metrics_summary = (state.get("metrics_analysis") or {}).get("summary", "")
    db_summary      = (state.get("db_analysis") or {}).get("summary", "")
    incident_type   = (state.get("incident_analysis") or {}).get("incident_type", "unknown")

    engine_root = engine_result.get("rootCause", engine_result.get("root_cause", ""))
    engine_conf = engine_result.get("confidence", 0)

    return f"""You are the Root Cause Specialist synthesising evidence from a multi-agent investigation.

Incident: {state.get("incident_title", "Unknown")}
Type: {incident_type}
Severity: {state.get("severity", "UNKNOWN")}
Service: {state.get("service_name", "Unknown")}

Investigator Notes:
{notes_text}

Log Analysis Summary: {log_summary or "not available"}
Metrics Analysis Summary: {metrics_summary or "not available"}
Database Analysis Summary: {db_summary or "not available"}

Deterministic Engine Hypothesis: {engine_root} (confidence={engine_conf})

Synthesise all evidence and provide:
1. The definitive root cause statement (precise, technical, 1-2 sentences).
2. Confidence score (0.0-1.0).
3. Primary root cause type (e.g. database_overload, memory_leak, cascading_failure).
4. Up to 5 contributing factors in priority order.
5. 2-3 alternative hypotheses that should be ruled out.
6. Recommended immediate action to mitigate the incident NOW.
"""


class RootCauseSpecialistAgent(BaseSpecialist):
    name = "root_cause_specialist"

    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        incident_data    = state.get("incident_data") or {}
        log_analysis     = state.get("log_analysis") or {}
        metrics_analysis = state.get("metrics_analysis") or {}
        db_analysis      = state.get("db_analysis") or {}
        incident_analysis = state.get("incident_analysis") or {}

        scenario = incident_data.get("scenario") or incident_analysis.get("incident_type", "generic")

        # ── deterministic engine ───────────────────────────────────────────
        # RootCauseEngine.analyze(incident_analysis, log_analysis, metrics_analysis,
        #   incident_title, incident_description, severity, base_service)
        if incident_analysis and log_analysis and metrics_analysis:
            engine_result_obj = _engine.analyze(
                incident_analysis=incident_analysis,
                log_analysis=log_analysis,
                metrics_analysis=metrics_analysis,
                incident_title=state.get("incident_title", ""),
                incident_description=state.get("incident_description", ""),
                severity=state.get("severity", "HIGH"),
                base_service=state.get("service_name", ""),
            )
        else:
            engine_result_obj = _engine.mock_analysis(
                scenario=scenario,
                base_service=state.get("service_name", ""),
                severity=state.get("severity", "HIGH"),
            )

        if hasattr(engine_result_obj, "to_state_dict"):
            engine_result = engine_result_obj.to_state_dict()
        elif hasattr(engine_result_obj, "to_dict"):
            engine_result = engine_result_obj.to_dict()
        else:
            engine_result = engine_result_obj if isinstance(engine_result_obj, dict) else {}

        # ── LLM synthesis ─────────────────────────────────────────────────
        notes_text = self._notes_summary(notes)
        llm_output: RootCauseLLMOutput | None = None

        if self.llm:
            try:
                llm_output = self.llm.generate_structured(
                    prompt=_build_rca_prompt(state, notes_text, engine_result),
                    schema=RootCauseLLMOutput,
                    system_prompt=(
                        "You are a senior SRE and root cause analysis expert. "
                        "Be precise, evidence-based, and technically rigorous."
                    ),
                )
            except Exception as exc:
                logger.warning("[root_cause_specialist] LLM failed: %s", exc)

        # ── merge engine + LLM + DB evidence ─────────────────────────────
        root_cause_analysis = dict(engine_result)

        if llm_output:
            root_cause_analysis.update({
                "rootCause":          llm_output.primary_cause,
                "root_cause":         llm_output.primary_cause,
                "confidence":         self._confidence(llm_output.confidence),
                "confidence_score":   self._confidence(llm_output.confidence),
                "evidence_narrative": llm_output.evidence_narrative,
                "contributing_factors": llm_output.contributing_factors,
                "alternative_hypotheses": [
                    h if isinstance(h, dict) else {"hypothesis": h, "confidence": 50}
                    for h in (llm_output.alternative_hypotheses or [])
                ],
                "recommended_immediate_action": llm_output.recommended_immediate_action,
            })

        # Incorporate DB analysis if present and has high confidence
        if db_analysis.get("db_issue_type", "none") != "none":
            db_conf = db_analysis.get("confidence", 0)
            if db_conf > 0.5:
                existing_factors = root_cause_analysis.get("contributing_factors") or []
                db_factor = (
                    f"Database: {db_analysis.get('db_issue_type')} — "
                    f"{db_analysis.get('summary', '')[:120]}"
                )
                if db_factor not in existing_factors:
                    root_cause_analysis["contributing_factors"] = [db_factor] + existing_factors
                root_cause_analysis["db_evidence"] = {
                    "type":       db_analysis.get("db_issue_type"),
                    "confidence": db_conf,
                    "summary":    db_analysis.get("summary"),
                    "actions":    db_analysis.get("recommended_db_actions", []),
                }

        root_cause_analysis.setdefault("scenario", scenario)
        root_cause_analysis.setdefault("analysed_at", datetime.now(timezone.utc).isoformat())

        # ── confidence for this specialist's finding ───────────────────────
        confidence = self._confidence(root_cause_analysis.get("confidence") or
                                      root_cause_analysis.get("confidence_score") or 0.5)

        # ── inter-agent notes ─────────────────────────────────────────────
        root_cause_summary = (
            root_cause_analysis.get("rootCause")
            or root_cause_analysis.get("root_cause")
            or "Root cause undetermined"
        )
        new_notes: list[AgentNote] = [
            self._post_note(
                from_agent=self.name,
                to_agent="remediation_specialist",
                content=(
                    f"Root Cause: {root_cause_summary[:200]}. "
                    f"Confidence: {confidence:.0%}. "
                    f"Recommended immediate action: "
                    f"{root_cause_analysis.get('recommended_immediate_action', 'See full report')[:100]}"
                ),
                note_type="HANDOFF",
                priority="HIGH",
                metadata={
                    "root_cause_type": root_cause_analysis.get("rootCauseType", ""),
                    "confidence": confidence,
                    "db_involved": bool(db_analysis.get("db_issue_type", "none") != "none"),
                },
            )
        ]

        # ── working memory + episodic ─────────────────────────────────────
        memory_update = {
            "root_cause":      root_cause_summary,
            "confidence":      confidence,
            "root_cause_type": root_cause_analysis.get("rootCauseType", ""),
            "timestamp":       datetime.now(timezone.utc).isoformat(),
        }

        from app.workflows.multi_agent.memory import agent_memory
        agent_memory.save_episode(self.name, {
            "incident_type": scenario,
            "root_cause_type": root_cause_analysis.get("rootCauseType", ""),
            "confidence": confidence,
            "root_cause_summary": root_cause_summary[:120],
        })

        finding = self._make_finding(
            agent_name=self.name,
            finding=root_cause_summary[:200],
            confidence=confidence,
            reasoning="Synthesised from log, metrics, and DB investigator findings",
        )

        return {
            "root_cause_analysis": root_cause_analysis,
            "agent_notes":         new_notes,
            "findings":            [finding],
            "_memory_update":      memory_update,
            "investigation_phase": "AWAITING_APPROVAL",
        }


# singleton
root_cause_specialist = RootCauseSpecialistAgent()
