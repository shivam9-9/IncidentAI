"""
Investigation Workflow — LangGraph graph definition.

Topology
--------

    START
      │
      ▼
  incident_analyzer        (fetches incident, classifies type)
      │
      ▼
  log_analyzer             (fetches logs, identifies error patterns)
      │
      ▼
  metrics_analyzer         (fetches metric summaries, finds anomalies)
      │
      ▼
  root_cause_analyzer      (synthesises evidence → root cause + hypotheses)
      │
      ▼
  recommendation_generator (produces prioritised remediation items)
      │
      ▼
  report_generator         (compiles full RCA report)
      │
      ▼
    END

Design notes
------------
* Each node function calls ``agent.run(state)`` which returns a **partial**
  state dict.  LangGraph merges it with the global state using the field
  reducers defined in InvestigationState.
* Errors inside ``agent.run()`` are caught and added to the ``errors``
  accumulator — the workflow always reaches END even if individual agents fail.
* The graph is compiled once at module load and reused across requests.
* Both synchronous (``invoke``) and asynchronous (``ainvoke``, ``astream_events``)
  execution are supported — LangGraph runs sync nodes in a thread pool under
  ``ainvoke``.
"""

from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.agents.registry import agent_registry, PIPELINE_ORDER
from app.workflows.state import InvestigationState


def _make_node(agent_name: str):
    """Return a node function that delegates to the registered agent."""
    def node_fn(state: InvestigationState) -> dict:
        return agent_registry.get(agent_name).run(state)
    node_fn.__name__ = agent_name   # helps LangGraph event names
    return node_fn


def build_investigation_workflow() -> StateGraph:
    """
    Construct and wire the sequential investigation pipeline.
    Returns an uncompiled StateGraph (call ``.compile()`` to get a runnable).
    """
    graph = StateGraph(InvestigationState)

    # ── register nodes ────────────────────────────────────────────────────────
    for name in PIPELINE_ORDER:
        graph.add_node(name, _make_node(name))

    # ── wire edges (sequential pipeline) ─────────────────────────────────────
    graph.set_entry_point(PIPELINE_ORDER[0])

    for src, dst in zip(PIPELINE_ORDER, PIPELINE_ORDER[1:]):
        graph.add_edge(src, dst)

    # final node → END
    graph.add_edge(PIPELINE_ORDER[-1], END)

    return graph


# compile once — thread-safe, reused across requests
investigation_workflow = build_investigation_workflow().compile()
