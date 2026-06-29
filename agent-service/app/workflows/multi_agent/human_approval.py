"""
Human approval node — pauses the graph for human review before remediation.

LangGraph ``interrupt()`` is called inside the node, which causes the graph
execution to checkpoint and suspend.  Callers resume the graph by invoking
``app.invoke(Command(resume=<decision>), config)`` or the async equivalent.

Expected resume payload (dict)
───────────────────────────────
{
    "decision": "APPROVED" | "REJECTED" | "SKIPPED",
    "feedback": "free-text reviewer notes",
    "reviewer": "reviewer@example.com",
}

On rejection, the node records the outcome and the ``remediation_specialist``
will incorporate the feedback into its remediation plan.  The graph itself
does not loop back; a rejection is logged but execution still proceeds to
remediation so the investigation always completes.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from langgraph.types import interrupt

from app.workflows.multi_agent.state import MultiAgentState

logger = logging.getLogger(__name__)

_VALID_DECISIONS = {"APPROVED", "REJECTED", "SKIPPED"}


def human_approval_node(state: MultiAgentState) -> dict:
    """
    Suspension point for human review.

    Packages a ``human_review_data`` summary from the current state and
    calls ``interrupt()`` which causes LangGraph to checkpoint and suspend the
    workflow.  Execution resumes when the caller supplies a decision via
    ``Command(resume={...})``.

    If the graph is configured for auto-approval (e.g. in tests or when the
    executor skips human review), the ``interrupt()`` value will be the
    auto-approve dict provided by the executor.
    """
    rca = state.get("root_cause_analysis") or {}
    recommendations = state.get("recommendations") or []
    notes = state.get("agent_notes") or []

    # ── build review package ──────────────────────────────────────────────
    review_data: dict = {
        "investigation_id":    state.get("investigation_id", ""),
        "incident_title":      state.get("incident_title", ""),
        "severity":            state.get("severity", "UNKNOWN"),
        "root_cause":          rca.get("rootCause") or rca.get("root_cause") or "",
        "root_cause_type":     rca.get("rootCauseType") or rca.get("root_cause_type") or "",
        "confidence":          rca.get("confidence") or rca.get("confidence_score") or 0,
        "contributing_factors": rca.get("contributing_factors") or [],
        "evidence_count":      len(rca.get("evidence") or []),
        "recommended_action":  rca.get("recommended_immediate_action") or "",
        "top_recommendations": [
            r.get("title", r.get("action", "")) for r in (recommendations or [])[:3]
        ],
        "specialist_alerts": [
            n for n in notes
            if n.get("note_type") == "ALERT" and n.get("priority") == "HIGH"
        ],
        "requested_at": datetime.now(timezone.utc).isoformat(),
    }

    logger.info(
        "human_approval: investigation=%s severity=%s root_cause=%r confidence=%s",
        state.get("investigation_id"),
        state.get("severity"),
        review_data["root_cause"][:80],
        review_data["confidence"],
    )

    # ── suspend until resumed ─────────────────────────────────────────────
    # interrupt() raises NodeInterrupt internally; LangGraph catches it,
    # checkpoints state, and pauses execution.
    human_response = interrupt(review_data)

    # ── parse human response ──────────────────────────────────────────────
    decision  = "APPROVED"
    feedback  = ""
    reviewer  = "system"

    if isinstance(human_response, dict):
        raw_decision = human_response.get("decision", "APPROVED")
        decision = raw_decision if raw_decision in _VALID_DECISIONS else "APPROVED"
        feedback = human_response.get("feedback", "")
        reviewer = human_response.get("reviewer", "system")
    elif isinstance(human_response, str) and human_response in _VALID_DECISIONS:
        decision = human_response

    logger.info(
        "human_approval: decision=%s reviewer=%r investigation=%s",
        decision, reviewer, state.get("investigation_id"),
    )

    return {
        "human_approval_status":   decision,
        "human_feedback":          feedback,
        "human_reviewer":          reviewer,
        "human_review_data":       review_data,
        "investigation_phase":     "REMEDIATION",
    }
