"""
Multi-agent investigation graph (v2).

Topology
─────────
                         ┌──────────────────────────────────────────┐
                         │                                          │
    START                │              [loops back to              │
      │                  │               commander on              │
      ▼                  │               completion]               │
  incident_commander ──[conditional]──► log_investigator ──────────┤
      │                                                             │
      │                  ──────────────► metrics_investigator ──────┤
      │                                                             │
      │                  ──────────────► database_investigator ─────┘
      │
      └────────────────► root_cause_specialist
                               │
                               ▼
                         human_approval  ◄── interrupt() pauses here
                               │
                               ▼
                         remediation_specialist
                               │
                               ▼
                              END

Checkpointing & Memory
──────────────────────
The graph is compiled with a ``MemorySaver`` checkpointer so that
``interrupt()`` inside ``human_approval_node`` works correctly.  Each
investigation must use a unique ``thread_id`` (typically the investigation_id)
to keep state isolated.

InMemoryStore (``agent_memory``) is used for cross-node episodic memory and
is accessible via the module-level singleton in
``app.workflows.multi_agent.memory``.
"""

from __future__ import annotations

import logging

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from app.agents.specialists.database_investigator import database_investigator
from app.agents.specialists.incident_commander import incident_commander
from app.agents.specialists.log_investigator import log_investigator
from app.agents.specialists.metrics_investigator import metrics_investigator
from app.agents.specialists.remediation_specialist import remediation_specialist
from app.agents.specialists.root_cause_specialist import root_cause_specialist
from app.workflows.multi_agent.human_approval import human_approval_node
from app.workflows.multi_agent.routing import route_from_commander
from app.workflows.multi_agent.state import MultiAgentState

logger = logging.getLogger(__name__)

# ── node wrappers ─────────────────────────────────────────────────────────────
# Each specialist's `run()` method is the node function.

def _commander_node(state: MultiAgentState) -> dict:
    return incident_commander.run(state)

def _log_node(state: MultiAgentState) -> dict:
    return log_investigator.run(state)

def _metrics_node(state: MultiAgentState) -> dict:
    return metrics_investigator.run(state)

def _db_node(state: MultiAgentState) -> dict:
    return database_investigator.run(state)

def _rca_node(state: MultiAgentState) -> dict:
    return root_cause_specialist.run(state)

def _remediation_node(state: MultiAgentState) -> dict:
    return remediation_specialist.run(state)


# ── graph factory ─────────────────────────────────────────────────────────────

def build_multi_agent_graph() -> StateGraph:
    """
    Construct the multi-agent investigation graph.
    Returns an uncompiled ``StateGraph``.  Call ``.compile()`` to get a runnable.
    """
    graph = StateGraph(MultiAgentState)

    # ── nodes ──────────────────────────────────────────────────────────────
    graph.add_node("incident_commander",    _commander_node)
    graph.add_node("log_investigator",      _log_node)
    graph.add_node("metrics_investigator",  _metrics_node)
    graph.add_node("database_investigator", _db_node)
    graph.add_node("root_cause_specialist", _rca_node)
    graph.add_node("human_approval",        human_approval_node)
    graph.add_node("remediation_specialist",_remediation_node)

    # ── entry point ────────────────────────────────────────────────────────
    graph.set_entry_point("incident_commander")

    # ── commander → investigators (conditional) ────────────────────────────
    graph.add_conditional_edges(
        "incident_commander",
        route_from_commander,
        {
            "log_investigator":      "log_investigator",
            "metrics_investigator":  "metrics_investigator",
            "database_investigator": "database_investigator",
            "root_cause_specialist": "root_cause_specialist",
            END:                     END,
        },
    )

    # ── investigators → commander (loop back) ──────────────────────────────
    for investigator_node in (
        "log_investigator",
        "metrics_investigator",
        "database_investigator",
    ):
        graph.add_edge(investigator_node, "incident_commander")

    # ── root cause → human approval → remediation → END ───────────────────
    graph.add_edge("root_cause_specialist", "human_approval")
    graph.add_edge("human_approval",        "remediation_specialist")
    graph.add_edge("remediation_specialist", END)

    return graph


def compile_multi_agent_workflow():
    """
    Compile the multi-agent graph with a ``MemorySaver`` checkpointer.

    The MemorySaver enables:
    - ``interrupt()`` in human_approval_node to pause the graph
    - Graph state persistence across ``invoke`` / ``stream`` calls
    - Resume via ``Command(resume=...)``
    """
    graph = build_multi_agent_graph()
    checkpointer = MemorySaver()
    return graph.compile(checkpointer=checkpointer)


# ── module-level compiled workflow ────────────────────────────────────────────
# Compiled once at import time; reused across all requests.
multi_agent_workflow = compile_multi_agent_workflow()

logger.info("Multi-agent investigation workflow compiled successfully")
