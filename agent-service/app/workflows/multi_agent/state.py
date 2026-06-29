"""
MultiAgentState — shared state for the v2 multi-agent investigation workflow.

Design rules
────────────
* Annotated[list, operator.add] — accumulator fields (findings, errors, notes)
* Annotated[dict, _merge_dicts] — per-agent memory (each agent writes its own key)
* Annotated[list, add_messages]  — LangGraph message history for LLM context
* All other fields follow last-writer-wins semantics (TypedDict, total=False)

Agent communication model
──────────────────────────
Agents post ``AgentNote`` objects into ``agent_notes``.  Every note has a
``to_agent`` field — "" means broadcast.  Downstream agents call
``get_notes_for(state, agent_name)`` to retrieve notes addressed to them.

Investigation phases
────────────────────
TRIAGE → INVESTIGATION → SYNTHESIS → AWAITING_APPROVAL → REMEDIATION → COMPLETE
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal
from typing_extensions import TypedDict

from langgraph.graph.message import add_messages


# ── Primitive state types ─────────────────────────────────────────────────────

class AgentNote(TypedDict, total=False):
    """Structured message from one agent to another (or broadcast)."""
    id:          str
    from_agent:  str
    to_agent:    str   # "" = broadcast; agent name = direct
    content:     str
    note_type:   str   # FINDING | QUESTION | ALERT | HANDOFF | ESCALATION | SUMMARY
    priority:    str   # HIGH | MEDIUM | LOW
    timestamp:   str
    metadata:    dict  # optional structured payload (e.g. top evidence items)


class AgentFinding(TypedDict, total=False):
    agent_name:       str
    finding:          str
    confidence_score: float
    reasoning:        str
    timestamp:        str
    duration_ms:      int


class AgentError(TypedDict, total=False):
    agent_name: str
    error:      str
    timestamp:  str


InvestigationPhase = Literal[
    "TRIAGE",
    "INVESTIGATION",
    "SYNTHESIS",
    "AWAITING_APPROVAL",
    "REMEDIATION",
    "COMPLETE",
]

HumanApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED", "SKIPPED"]


# ── Reducer helpers ───────────────────────────────────────────────────────────

def _merge_dicts(left: dict, right: dict) -> dict:
    """
    Reducer for ``agent_memories``.  Merges two dicts shallowly; per-agent
    keys are updated but not deleted.
    """
    return {**left, **right}


# ── Top-level state ───────────────────────────────────────────────────────────

class MultiAgentState(TypedDict, total=False):
    """
    Shared state passed through every node of the multi-agent workflow.

    Reducers
    --------
    findings, errors, agent_notes, completed_agents — accumulated (operator.add)
    agent_memories — merged (per-agent dict merge)
    messages       — LangGraph message history (add_messages)
    """

    # ── investigation identity ─────────────────────────────────────────────
    investigation_id:      str
    incident_id:           str
    incident_title:        str
    incident_description:  str
    severity:              str   # CRITICAL | HIGH | MEDIUM | LOW
    service_name:          str

    # ── inter-agent messages (LangGraph standard) ─────────────────────────
    messages: Annotated[list, add_messages]

    # ── cross-agent notes ─────────────────────────────────────────────────
    agent_notes: Annotated[list[AgentNote], operator.add]

    # ── supervisor routing ────────────────────────────────────────────────
    next_agent:              str   # which node to route to next
    investigation_phase:     str   # InvestigationPhase value
    investigation_plan:      dict  # Commander's parsed plan
    dispatched_investigators: list[str]
    pending_investigators:    list[str]

    # ── raw evidence ─────────────────────────────────────────────────────
    incident_data:  dict
    raw_logs:       list[dict[str, Any]]
    raw_metrics:    list[dict[str, Any]]

    # ── per-phase analysis outputs ────────────────────────────────────────
    incident_analysis:    dict   # from IncidentCommander (triage phase)
    log_analysis:         dict   # from LogInvestigator
    metrics_analysis:     dict   # from MetricsInvestigator
    db_analysis:          dict   # from DatabaseInvestigator
    root_cause_analysis:  dict   # from RootCauseSpecialist
    recommendation_result: dict  # from RemediationSpecialist
    recommendations:       list
    rca_report:            dict

    # ── agent memory (per-agent key-value store within this investigation) ─
    agent_memories: Annotated[dict, _merge_dicts]

    # ── accumulating lists ────────────────────────────────────────────────
    findings: Annotated[list[AgentFinding], operator.add]
    errors:   Annotated[list[AgentError],   operator.add]

    # ── tracking ─────────────────────────────────────────────────────────
    completed_agents: Annotated[list[str], operator.add]
    current_agent:    str
    started_at:       str
    completed_at:     str

    # ── human approval ────────────────────────────────────────────────────
    human_approval_required: bool
    human_approval_status:   str   # HumanApprovalStatus value
    human_feedback:          str
    human_reviewer:          str
    human_review_data:       dict  # payload sent to human for review


# ── Helper functions ──────────────────────────────────────────────────────────

def get_notes_for(state: MultiAgentState, agent_name: str) -> list[AgentNote]:
    """Return all notes broadcast or addressed directly to ``agent_name``."""
    return [
        n for n in (state.get("agent_notes") or [])
        if not n.get("to_agent") or n.get("to_agent") == agent_name
    ]


def get_pending_investigators(state: MultiAgentState) -> list[str]:
    return list(state.get("pending_investigators") or [])


def get_investigation_phase(state: MultiAgentState) -> str:
    return state.get("investigation_phase") or "TRIAGE"
