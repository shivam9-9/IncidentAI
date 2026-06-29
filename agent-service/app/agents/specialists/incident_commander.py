"""
Incident Commander — supervisor agent for the multi-agent workflow.

Responsibilities
────────────────
* TRIAGE phase  — classify the incident, create an investigation plan, decide
  which specialists to dispatch, broadcast context to all investigators.
* INVESTIGATION phase — route each pending investigator in sequence, detecting
  when all investigators have completed and transitioning to SYNTHESIS.
* SYNTHESIS phase — route to the RootCauseSpecialist once all evidence is in.

The commander runs multiple times (it is the hub of the supervisor pattern):
  run #1   → TRIAGE     → sets next_agent = first investigator
  run #2…n → INVESTIGATION → routes through pending investigators
  run #N   → INVESTIGATION (empty pending) → routes to root_cause_specialist

The ``next_agent`` field in the returned state update drives the conditional
edge that LangGraph evaluates to pick the next node.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.agents.specialists.base_specialist import BaseSpecialist
from app.llm.schemas import InvestigationPlan
from app.workflows.multi_agent.memory import agent_memory
from app.workflows.multi_agent.state import (
    AgentNote,
    MultiAgentState,
    get_investigation_phase,
    get_pending_investigators,
)

logger = logging.getLogger(__name__)

# Default investigator sequence (DB is added conditionally)
_DEFAULT_INVESTIGATORS = ["log_investigator", "metrics_investigator"]
_DB_INVESTIGATOR = "database_investigator"

# Keywords that trigger DB investigation
_DB_KEYWORDS = {
    "database", "db", "postgres", "mysql", "mongo", "redis", "sql",
    "query", "connection pool", "timeout", "slow query", "deadlock",
    "lock", "transaction", "migration", "schema", "index",
}


def _needs_db_investigation(state: MultiAgentState) -> bool:
    """Return True if the incident likely involves a database."""
    text = " ".join([
        (state.get("incident_title") or ""),
        (state.get("incident_description") or ""),
        (state.get("service_name") or ""),
    ]).lower()
    return any(kw in text for kw in _DB_KEYWORDS)


def _build_triage_prompt(state: MultiAgentState) -> str:
    return f"""You are the Incident Commander overseeing a production incident investigation.

Incident Details:
- Title: {state.get("incident_title", "Unknown")}
- Description: {state.get("incident_description", "No description provided")}
- Severity: {state.get("severity", "UNKNOWN")}
- Affected Service: {state.get("service_name", "Unknown")}

Your task:
1. Classify the incident type.
2. Assess which specialist investigators are needed.
3. Determine if database investigation is required.
4. Write a broadcast note to all investigators with key context.
5. Propose a leading hypothesis.

Available investigators: log_investigator, metrics_investigator, database_investigator.
Always include log_investigator and metrics_investigator.
"""


class IncidentCommanderAgent(BaseSpecialist):
    """
    Supervisor agent that orchestrates the multi-agent investigation.
    """

    name = "incident_commander"

    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        phase = get_investigation_phase(state)

        if phase == "TRIAGE":
            return self._handle_triage(state)
        elif phase == "INVESTIGATION":
            return self._handle_investigation(state)
        elif phase == "SYNTHESIS":
            return self._handle_synthesis(state)
        else:
            logger.warning("[incident_commander] unexpected phase %r — routing to END", phase)
            return {"next_agent": "END", "investigation_phase": "COMPLETE"}

    # ── triage ────────────────────────────────────────────────────────────

    def _handle_triage(self, state: MultiAgentState) -> dict:
        """Classify the incident and build the investigation plan."""
        inv_id = state.get("investigation_id", "unknown")
        logger.info("[incident_commander] TRIAGE — investigation=%s", inv_id)

        plan: InvestigationPlan | None = None
        if self.llm:
            try:
                plan = self.llm.generate_structured(
                    prompt=_build_triage_prompt(state),
                    schema=InvestigationPlan,
                    system_prompt=(
                        "You are a senior incident commander performing rapid triage. "
                        "Be concise, decisive, and evidence-based."
                    ),
                )
            except Exception as exc:
                logger.warning("[incident_commander] LLM triage failed: %s", exc)

        # ── build investigator list ────────────────────────────────────────
        if plan is not None:
            investigators = list(plan.investigators_needed or _DEFAULT_INVESTIGATORS)
            # normalise to known names
            known = {"log_investigator", "metrics_investigator", "database_investigator"}
            investigators = [i for i in investigators if i in known]
            if "log_investigator" not in investigators:
                investigators.insert(0, "log_investigator")
            if "metrics_investigator" not in investigators:
                investigators.insert(1, "metrics_investigator")
            db_needed = plan.db_investigation_likely or _needs_db_investigation(state)
        else:
            investigators = list(_DEFAULT_INVESTIGATORS)
            db_needed = _needs_db_investigation(state)

        if db_needed and _DB_INVESTIGATOR not in investigators:
            investigators.append(_DB_INVESTIGATOR)

        logger.info("[incident_commander] plan: investigators=%s", investigators)

        # ── broadcast note to all specialists ─────────────────────────────
        broadcast_content = (
            plan.commander_broadcast
            if plan and plan.commander_broadcast
            else (
                f"Incident: {state.get('incident_title')}. "
                f"Severity: {state.get('severity')}. "
                f"Service: {state.get('service_name')}. "
                "Focus on error spikes, latency degradation, and resource exhaustion."
            )
        )

        broadcast_note = self._post_note(
            from_agent=self.name,
            to_agent="",   # broadcast
            content=broadcast_content,
            note_type="HANDOFF",
            priority="HIGH",
            metadata={
                "incident_type": plan.incident_type if plan else "unknown",
                "priority_hypothesis": plan.priority_hypothesis if plan else "",
            },
        )

        plan_dict = (
            plan.model_dump()
            if plan is not None
            else {
                "incident_type": "unknown",
                "investigators_needed": investigators,
                "db_investigation_likely": db_needed,
            }
        )

        # ── incident analysis stub (filled by commander in triage) ────────
        incident_analysis = {
            "incident_type":      plan_dict.get("incident_type", "unknown"),
            "severity":           state.get("severity", "UNKNOWN"),
            "affected_services":  plan_dict.get("affected_services", [state.get("service_name", "")]),
            "investigation_plan": plan_dict,
            "triage_timestamp":   datetime.now(timezone.utc).isoformat(),
        }

        # Save triage to episodic memory
        agent_memory.save_episode(self.name, {
            "incident_type": plan_dict.get("incident_type"),
            "severity": state.get("severity"),
            "investigators_used": investigators,
        })

        return {
            "investigation_phase":     "INVESTIGATION",
            "next_agent":              investigators[0] if investigators else "root_cause_specialist",
            "dispatched_investigators": investigators,
            "pending_investigators":    investigators[1:],
            "investigation_plan":       plan_dict,
            "incident_analysis":        incident_analysis,
            "agent_notes":             [broadcast_note],
            "completed_agents":        [self.name],
            "_memory_update": {
                "triage": plan_dict,
                "investigators": investigators,
            },
        }

    # ── investigation routing ──────────────────────────────────────────────

    def _handle_investigation(self, state: MultiAgentState) -> dict:
        """Route to the next pending investigator or move to SYNTHESIS."""
        pending = get_pending_investigators(state)
        completed = set(state.get("completed_agents") or [])

        if pending:
            next_inv = pending[0]
            logger.info(
                "[incident_commander] routing to %s — remaining=%s",
                next_inv, pending[1:],
            )
            return {
                "next_agent":           next_inv,
                "pending_investigators": pending[1:],
            }

        # All investigators done → synthesise
        logger.info("[incident_commander] all investigators complete — routing to root_cause_specialist")
        return {
            "next_agent":          "root_cause_specialist",
            "investigation_phase": "SYNTHESIS",
        }

    # ── synthesis ──────────────────────────────────────────────────────────

    def _handle_synthesis(self, state: MultiAgentState) -> dict:
        """Should not normally be called — routing is done from INVESTIGATION."""
        return {
            "next_agent":          "root_cause_specialist",
            "investigation_phase": "SYNTHESIS",
        }


# ── module-level singleton ─────────────────────────────────────────────────
incident_commander = IncidentCommanderAgent()
