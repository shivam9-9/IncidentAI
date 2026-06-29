"""
Remediation Specialist — generates recommendations and the final RCA report.

Responsibilities
────────────────
* Reads the HANDOFF note from root_cause_specialist.
* Incorporates human reviewer feedback (from human_approval_status + human_feedback).
* Runs RecommendationEngine and enriches with LLM.
* Builds the full RCA report via ReportBuilder.
* Uses LLM ExecutiveSummaryOutput to produce a polished executive summary.
* Posts a SUMMARY broadcast note with the incident resolution.
* Saves a complete investigation summary to episodic memory.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.recommendation.engine import RecommendationEngine
from app.agents.report.builder import ReportBuilder
from app.agents.specialists.base_specialist import BaseSpecialist
from app.llm.schemas import ExecutiveSummaryOutput, RecommendationEnrichment
from app.workflows.multi_agent.state import AgentNote, MultiAgentState

logger = logging.getLogger(__name__)

_rec_engine     = RecommendationEngine()
_report_builder = ReportBuilder()


def _build_rec_prompt(
    state: MultiAgentState,
    notes_text: str,
    rec_text: str,
    human_feedback: str,
) -> str:
    rca = state.get("root_cause_analysis") or {}
    return f"""You are the Remediation Specialist generating a comprehensive remediation plan.

Incident: {state.get("incident_title", "Unknown")}
Severity: {state.get("severity", "UNKNOWN")}
Root Cause: {rca.get("rootCause", rca.get("root_cause", "unknown"))}
Confidence: {rca.get("confidence", 0):.0%}

Human Reviewer Feedback: {human_feedback or "No additional feedback."}

Notes from investigators:
{notes_text}

Proposed remediation actions:
{rec_text}

Provide:
1. A risk assessment of NOT implementing these recommendations.
2. Priority reasoning — why immediate actions must precede short/long-term ones.
3. Any additional incident-specific actions not covered in the standard list.
"""


def _build_exec_summary_prompt(state: MultiAgentState, report_md: str) -> str:
    return f"""You are a senior SRE writing an executive summary for a completed RCA report.

Incident: {state.get("incident_title", "Unknown")}
Severity: {state.get("severity", "UNKNOWN")}
Service: {state.get("service_name", "Unknown")}

Full Report (abbreviated):
{report_md[:2000]}

Write:
1. A 3-paragraph executive summary for a non-technical C-suite audience.
2. 3-5 bullet-point key findings.
3. A quantified business impact statement.
4. 2-4 lessons learned / systemic improvements.
"""


def _build_v2_compatible_state(state: MultiAgentState) -> dict:
    """
    Build a dict compatible with the v1 InvestigationState structure so that
    ReportBuilder (which was built against v1 state) can consume it.
    """
    return {
        "investigation_id":       state.get("investigation_id", ""),
        "incident_id":            state.get("incident_id", ""),
        "incident_title":         state.get("incident_title", ""),
        "incident_description":   state.get("incident_description", ""),
        "severity":               state.get("severity", "UNKNOWN"),
        "service_name":           state.get("service_name", ""),
        "incident_analysis":      state.get("incident_analysis") or {},
        "log_analysis":           state.get("log_analysis") or {},
        "metrics_analysis":       state.get("metrics_analysis") or {},
        "root_cause_analysis":    state.get("root_cause_analysis") or {},
        "recommendation_result":  state.get("recommendation_result") or {},
        "recommendations":        state.get("recommendations") or [],
        "findings":               state.get("findings") or [],
        "errors":                 state.get("errors") or [],
        "started_at":             state.get("started_at") or datetime.now(timezone.utc).isoformat(),
    }


class RemediationSpecialistAgent(BaseSpecialist):
    name = "remediation_specialist"

    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        rca              = state.get("root_cause_analysis") or {}
        incident_data    = state.get("incident_data") or {}
        human_feedback   = state.get("human_feedback") or ""
        approval_status  = state.get("human_approval_status") or "APPROVED"
        log_analysis     = state.get("log_analysis") or {}
        metrics_analysis = state.get("metrics_analysis") or {}
        db_analysis      = state.get("db_analysis") or {}

        scenario = incident_data.get("scenario") or (
            state.get("incident_analysis") or {}
        ).get("incident_type", "generic")

        # ── recommendation engine ──────────────────────────────────────────
        # RecommendationEngine.generate(scenario, severity, root_cause, log_analysis, metrics_analysis)
        rec_result_obj = _rec_engine.generate(
            scenario=scenario,
            severity=state.get("severity", "HIGH"),
            root_cause=rca,
            log_analysis=log_analysis,
            metrics_analysis=metrics_analysis,
        )

        if hasattr(rec_result_obj, "to_state_dict"):
            rec_result = rec_result_obj.to_state_dict()
        elif hasattr(rec_result_obj, "to_dict"):
            rec_result = rec_result_obj.to_dict()
        else:
            rec_result = rec_result_obj if isinstance(rec_result_obj, dict) else {}

        # Flat recommendations list (immediate + short_term + long_term)
        recommendations = (
            rec_result.get("immediate", [])
            + rec_result.get("short_term", [])
            + rec_result.get("long_term", [])
        )
        if not recommendations:
            recommendations = rec_result.get("recommendations", [])

        # Incorporate DB-specific recommended actions if present
        if db_analysis:
            db_actions = db_analysis.get("recommended_db_actions") or []
            for action in db_actions:
                db_rec = {
                    "title": action,
                    "action": action,
                    "category": "database",
                    "priority": "HIGH",
                    "time_to_implement": "immediate",
                    "impact_score": 0.8,
                }
                if db_rec not in recommendations:
                    recommendations.insert(0, db_rec)

        # Add human feedback note if rejection
        if approval_status == "REJECTED" and human_feedback:
            logger.info("[remediation_specialist] incorporating reviewer feedback: %r", human_feedback[:100])
            # Insert as a top priority recommendation
            recommendations.insert(0, {
                "title":  f"Reviewer Feedback: {human_feedback[:80]}",
                "action": human_feedback,
                "category": "reviewer_note",
                "priority": "HIGH",
                "time_to_implement": "immediate",
                "impact_score": 1.0,
            })

        rec_result["final_recommendations"] = recommendations

        # ── LLM recommendation enrichment ─────────────────────────────────
        notes_text = self._notes_summary(notes)
        rec_text = "\n".join(
            f"- [{r.get('priority','?')}] {r.get('title', r.get('action',''))}"
            for r in recommendations[:10]
        )

        enrichment: RecommendationEnrichment | None = None
        if self.llm and recommendations:
            try:
                enrichment = self.llm.generate_structured(
                    prompt=_build_rec_prompt(state, notes_text, rec_text, human_feedback),
                    schema=RecommendationEnrichment,
                    system_prompt=(
                        "You are a senior SRE crafting a comprehensive incident remediation plan."
                    ),
                )
            except Exception as exc:
                logger.warning("[remediation_specialist] LLM rec enrichment failed: %s", exc)

        if enrichment:
            rec_result["context_summary"]   = enrichment.context_summary
            rec_result["risk_assessment"]   = enrichment.risk_assessment
            rec_result["priority_reasoning"] = enrichment.priority_reasoning
            rec_result["additional_actions"] = enrichment.additional_actions

        # ── build RCA report ───────────────────────────────────────────────
        v2_state = _build_v2_compatible_state(state)
        v2_state["recommendation_result"] = rec_result
        # ReportBuilder expects "recommendations" as a list of dicts
        v2_state["recommendations"]       = recommendations

        report = None
        report_error: str = ""
        try:
            report = _report_builder.build(v2_state)
        except Exception as exc:
            logger.warning("[remediation_specialist] ReportBuilder failed: %s", exc)
            report_error = str(exc)

        rca_report = report.to_state_dict() if report is not None else {"error": report_error}

        # ── LLM executive summary ─────────────────────────────────────────
        exec_summary: ExecutiveSummaryOutput | None = None
        if self.llm and report is not None:
            try:
                report_md = report.to_markdown()[:3000]
                exec_summary = self.llm.generate_structured(
                    prompt=_build_exec_summary_prompt(state, report_md),
                    schema=ExecutiveSummaryOutput,
                    system_prompt=(
                        "You are writing an executive incident summary for senior leadership."
                    ),
                )
            except Exception as exc:
                logger.warning("[remediation_specialist] LLM exec summary failed: %s", exc)

        if exec_summary:
            rca_report["executive_summary"] = exec_summary.executive_summary
            rca_report["key_findings"]      = exec_summary.key_findings
            rca_report["business_impact"]   = exec_summary.business_impact
            rca_report["lessons_learned"]   = exec_summary.lessons_learned

        # ── inter-agent notes ─────────────────────────────────────────────
        new_notes: list[AgentNote] = [
            self._post_note(
                from_agent=self.name,
                to_agent="",   # broadcast
                content=(
                    f"Investigation complete. Root cause: "
                    f"{(rca.get('rootCause') or rca.get('root_cause', 'unknown'))[:120]}. "
                    f"Generated {len(recommendations)} recommendations. "
                    f"Human approval: {approval_status}."
                ),
                note_type="SUMMARY",
                priority="MEDIUM",
                metadata={
                    "recommendation_count": len(recommendations),
                    "approval_status": approval_status,
                },
            )
        ]

        # ── episodic memory ───────────────────────────────────────────────
        from app.workflows.multi_agent.memory import agent_memory
        inv_id = state.get("investigation_id", "")
        agent_memory.save_investigation_summary(inv_id, {
            "incident_title":    state.get("incident_title", ""),
            "incident_type":     scenario,
            "severity":          state.get("severity", "UNKNOWN"),
            "root_cause":        (rca.get("rootCause") or rca.get("root_cause", ""))[:120],
            "confidence":        rca.get("confidence", 0),
            "recommendation_count": len(recommendations),
            "approval_status":   approval_status,
            "human_reviewer":    state.get("human_reviewer", ""),
        })

        agent_memory.save_episode(self.name, {
            "scenario":          scenario,
            "root_cause_type":   rca.get("rootCauseType", rca.get("root_cause_type", "")),
            "rec_count":         len(recommendations),
            "approval_status":   approval_status,
        })

        memory_update = {
            "completed_at":       datetime.now(timezone.utc).isoformat(),
            "recommendation_count": len(recommendations),
        }

        finding = self._make_finding(
            agent_name=self.name,
            finding=f"Generated {len(recommendations)} recommendations for root cause: "
                    f"{(rca.get('rootCause') or rca.get('root_cause', ''))[:80]}",
            confidence=rca.get("confidence", 0.5),
            reasoning="Remediation plan based on all investigator findings + human feedback",
        )

        return {
            "recommendation_result": rec_result,
            "recommendations":       recommendations,
            "rca_report":            rca_report,
            "completed_at":          datetime.now(timezone.utc).isoformat(),
            "investigation_phase":   "COMPLETE",
            "agent_notes":           new_notes,
            "findings":              [finding],
            "_memory_update":        memory_update,
        }


# singleton
remediation_specialist = RemediationSpecialistAgent()
