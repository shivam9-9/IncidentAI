"""
Recommendation Generator Agent
───────────────────────────────
Node 5 of 6.  Produces a ranked, 3-tier remediation plan from the upstream
analysis chain (incident → log → metrics → root_cause).

Recommendations are organised into three temporal tiers:

  Immediate  (< 30 min)  — stop the bleeding, restore service.
  Short-Term (hours-days) — stabilise and prevent immediate recurrence.
  Long-Term  (days-weeks) — architectural fixes and prevention.

Within each tier, items are ranked by:
  impact_score = confidence × 0.40 + priority_weight × 0.35 + impact_weight × 0.25

Structured output
-----------------
``state["recommendation_result"]`` — ``RecommendationResult.to_state_dict()``:
    {
        "immediate":       list[dict],   # ← primary tier
        "short_term":      list[dict],   # ← primary tier
        "long_term":       list[dict],   # ← primary tier
        "recommendations": list[dict],   # flat sorted (backward-compat)
        "summary":         str,
        "scenario":        str,
        "total_count":     int,
        ...
    }

``state["recommendations"]`` — the legacy flat list (for backward compatibility
with the report generator and existing tests).

Each recommendation dict contains:
    {
        "id":               str,
        "category":         "IMMEDIATE" | "SHORT_TERM" | "LONG_TERM",
        "priority":         "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
        "impact":           "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
        "title":            str,
        "description":      str,
        "action_items":     list[str],
        "estimated_effort": str,
        "rationale":        str,
        "confidence":       float,
        "impact_score":     float,
        "tags":             list[str],
    }

Consumes: ``incident_title``, ``incident_description``, ``severity``,
          ``root_cause_analysis``, ``log_analysis``, ``metrics_analysis``
Produces: ``recommendation_result``, ``recommendations``
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent
from app.agents.recommendation.engine import RecommendationEngine
from app.llm.schemas import RecommendationEnrichment
from app.workflows.state import InvestigationState

_engine = RecommendationEngine()


class RecommendationGeneratorAgent(BaseAgent):
    name        = "recommendation_generator"
    description = (
        "Generates a ranked 3-tier remediation plan: immediate fixes (< 30 min), "
        "short-term stabilisation (hours-days), and long-term prevention (days-weeks)"
    )

    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        title            = state.get("incident_title", "")
        description      = state.get("incident_description", "")
        severity         = state.get("severity", "MEDIUM")
        root_cause       = state.get("root_cause_analysis") or {}
        log_analysis     = state.get("log_analysis")        or {}
        metrics_analysis = state.get("metrics_analysis")    or {}

        # ── 1. Determine scenario ─────────────────────────────────────────────
        # Prefer the scenario field written by the RCA agent; fall back to
        # keyword detection from the incident title/description.
        scenario = (
            root_cause.get("scenario")
            or self._detect_scenario(title, description)
        )

        # ── 2. Generate recommendations (deterministic engine) ───────────────
        result = _engine.generate(
            scenario         = scenario,
            severity         = severity,
            root_cause       = root_cause,
            log_analysis     = log_analysis,
            metrics_analysis = metrics_analysis,
        )

        state_dict = result.to_state_dict()

        # ── 3. LLM enrichment — contextual rationale + priority reasoning ─────
        primary_cause = root_cause.get("rootCause") or root_cause.get("root_cause", "Unknown")
        factors       = root_cause.get("contributing_factors") or []
        imm_titles    = [r.get("title", "") for r in state_dict.get("immediate", [])[:3]]
        st_titles     = [r.get("title", "") for r in state_dict.get("short_term", [])[:3]]

        llm_prompt = (
            f"Provide contextual enrichment for incident remediation recommendations.\n\n"
            f"Incident: {title} (severity={severity})\n"
            f"Root cause: {primary_cause}\n"
            f"Contributing factors:\n"
            + "\n".join(f"  • {f}" for f in factors[:5]) + "\n\n"
            f"Immediate actions planned: {', '.join(imm_titles) or 'none'}\n"
            f"Short-term actions planned: {', '.join(st_titles) or 'none'}\n\n"
            f"Provide: context summary (why these recommendations), risk assessment "
            f"(risk of inaction), priority reasoning (why immediate before short-term), "
            f"and any additional incident-specific actions not in the standard plan."
        )
        llm_result: RecommendationEnrichment | None = self.llm.generate_structured(
            prompt        = llm_prompt,
            schema        = RecommendationEnrichment,
            system_prompt = (
                "You are a senior SRE contextualising remediation recommendations "
                "for a production incident. Be specific and action-oriented."
            ),
            agent_name    = self.name,
        )

        # Merge LLM enrichment into the state dict
        if llm_result is not None:
            state_dict["context_summary"]       = llm_result.context_summary
            state_dict["risk_assessment"]        = llm_result.risk_assessment
            state_dict["priority_reasoning"]     = llm_result.priority_reasoning
            if llm_result.additional_actions:
                state_dict["additional_actions"] = llm_result.additional_actions

        # ── 4. Persist to state ───────────────────────────────────────────────
        return {
            "recommendation_result": state_dict,
            # Legacy flat list kept for backward compat (report_generator reads this)
            "recommendations": state_dict["recommendations"],
        }
