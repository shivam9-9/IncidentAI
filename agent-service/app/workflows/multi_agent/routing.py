"""
Routing helpers for the multi-agent investigation workflow.

The Incident Commander sets ``state["next_agent"]`` and the
``route_from_commander`` function translates that into a LangGraph edge target.

Valid routing targets (must match node names in graph.py)
──────────────────────────────────────────────────────────
    log_investigator
    metrics_investigator
    database_investigator
    root_cause_specialist
    END  (terminates workflow)
"""

from __future__ import annotations

import logging

from langgraph.graph import END

from app.workflows.multi_agent.state import MultiAgentState

logger = logging.getLogger(__name__)

_INVESTIGATOR_NODES = frozenset({
    "log_investigator",
    "metrics_investigator",
    "database_investigator",
})

_SPECIALIST_NODES = frozenset({
    "root_cause_specialist",
})

_ALL_VALID_TARGETS = _INVESTIGATOR_NODES | _SPECIALIST_NODES | {"END"}


def route_from_commander(state: MultiAgentState) -> str:
    """
    Conditional edge function called after every ``incident_commander`` run.

    Reads ``state["next_agent"]`` and returns the appropriate node name.
    Falls back to END if the target is unknown.
    """
    next_agent = (state.get("next_agent") or "").strip()

    if next_agent in _ALL_VALID_TARGETS and next_agent != "END":
        logger.debug("route_from_commander → %s", next_agent)
        return next_agent

    if next_agent in ("END", "end", ""):
        logger.debug("route_from_commander → END")
        return END

    logger.warning("route_from_commander: unknown target %r — routing to END", next_agent)
    return END
