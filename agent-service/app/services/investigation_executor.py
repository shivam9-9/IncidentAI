"""
Investigation Executor
──────────────────────
Wraps the LangGraph workflow with three execution modes:

1. ``execute(payload)``         — synchronous (blocks until done)
2. ``async_execute(payload)``   — awaitable (non-blocking FastAPI usage)
3. ``stream_events(payload)``   — async generator of SSE-ready event dicts

Progress tracking
-----------------
A simple in-memory store maps ``investigation_id`` → current status dict
so clients can poll ``GET /investigations/{id}/status`` while a background
execution is running.  (Replace with Redis for multi-process deployments.)
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from app.agents.registry import PIPELINE_ORDER
from app.workflows.investigation_workflow import investigation_workflow
from app.workflows.state import InvestigationState

logger = logging.getLogger(__name__)

# ── in-memory stores ─────────────────────────────────────────────────────────

_progress: dict[str, dict[str, Any]] = {}
_states:   dict[str, Any]             = {}   # investigation_id → full InvestigationState


def _initial_state(payload: dict[str, Any]) -> InvestigationState:
    return InvestigationState(
        investigation_id  = payload.get("investigation_id", ""),
        incident_id       = payload.get("incident_id", ""),
        incident_title    = payload.get("incident_title", "Untitled Incident"),
        incident_description = payload.get("incident_description", ""),
        severity          = payload.get("severity", "MEDIUM"),
        service_name      = payload.get("service_name", ""),
        findings          = [],
        errors            = [],
        recommendations   = [],
        messages          = [],
        completed_agents  = [],
        started_at        = datetime.now(timezone.utc).isoformat(),
    )


class InvestigationExecutor:
    """Framework for executing the LangGraph investigation workflow."""

    def __init__(self) -> None:
        self.workflow = investigation_workflow

    # ── synchronous ───────────────────────────────────────────────────────────

    def execute(self, payload: dict[str, Any]) -> InvestigationState:
        """Block until the workflow completes.  Suitable for background threads."""
        inv_id = payload.get("investigation_id", "")
        _progress[inv_id] = {"status": "RUNNING", "completed_agents": [], "started_at": datetime.now(timezone.utc).isoformat()}
        try:
            result = self.workflow.invoke(_initial_state(payload))
            _progress[inv_id] = {
                "status":            "COMPLETED",
                "completed_agents":  result.get("completed_agents", []),
                "errors":            result.get("errors", []),
                "completed_at":      result.get("completed_at"),
            }
            _states[inv_id] = result
            return result
        except Exception as exc:
            logger.exception("Workflow failed for investigation %s", inv_id)
            _progress[inv_id] = {"status": "FAILED", "error": str(exc)}
            raise

    # ── async ─────────────────────────────────────────────────────────────────

    async def async_execute(self, payload: dict[str, Any]) -> InvestigationState:
        """
        Await the workflow without blocking the FastAPI event loop.
        LangGraph's ainvoke runs sync nodes in a thread-pool executor.
        """
        inv_id = payload.get("investigation_id", "")
        _progress[inv_id] = {"status": "RUNNING", "completed_agents": [], "started_at": datetime.now(timezone.utc).isoformat()}
        try:
            result = await self.workflow.ainvoke(_initial_state(payload))
            _progress[inv_id] = {
                "status":            "COMPLETED",
                "completed_agents":  result.get("completed_agents", []),
                "errors":            result.get("errors", []),
                "completed_at":      result.get("completed_at"),
            }
            _states[inv_id] = result
            return result
        except Exception as exc:
            logger.exception("Async workflow failed for investigation %s", inv_id)
            _progress[inv_id] = {"status": "FAILED", "error": str(exc)}
            raise

    # ── streaming ─────────────────────────────────────────────────────────────

    async def stream_events(self, payload: dict[str, Any]) -> AsyncIterator[str]:
        """
        Async generator that yields Server-Sent Event strings.

        Each yielded value is a complete ``data: {...}\\n\\n`` SSE frame.
        Event types:
          - ``workflow_start``   : workflow has started
          - ``agent_start``      : a node began execution
          - ``agent_complete``   : a node finished; includes partial state update
          - ``workflow_complete``: all nodes finished; includes full result
          - ``error``            : unhandled workflow error
        """
        inv_id = payload.get("investigation_id", "")
        _progress[inv_id] = {"status": "RUNNING", "completed_agents": [], "started_at": datetime.now(timezone.utc).isoformat()}

        def _sse(data: dict[str, Any]) -> str:
            return f"data: {json.dumps(data, default=str)}\n\n"

        yield _sse({
            "type":             "workflow_start",
            "investigation_id": inv_id,
            "pipeline":         PIPELINE_ORDER,
            "timestamp":        datetime.now(timezone.utc).isoformat(),
        })

        try:
            final_state: InvestigationState | None = None

            async for event in self.workflow.astream_events(
                _initial_state(payload), version="v2"
            ):
                kind      = event.get("event", "")
                node_name = event.get("name", "")

                if kind == "on_chain_start" and node_name in PIPELINE_ORDER:
                    _progress[inv_id].setdefault("completed_agents", [])
                    yield _sse({
                        "type":      "agent_start",
                        "agent":     node_name,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })

                elif kind == "on_chain_end" and node_name in PIPELINE_ORDER:
                    output = event.get("data", {}).get("output", {})
                    # Extract just the finding added by this node
                    new_findings = output.get("findings", [])
                    finding = new_findings[-1] if new_findings else None

                    completed = _progress[inv_id].get("completed_agents", [])
                    if node_name not in completed:
                        completed.append(node_name)
                    _progress[inv_id]["completed_agents"] = completed

                    yield _sse({
                        "type":              "agent_complete",
                        "agent":             node_name,
                        "finding":           finding,
                        "completed_agents":  completed,
                        "timestamp":         datetime.now(timezone.utc).isoformat(),
                    })

                elif kind == "on_chain_end" and node_name == "LangGraph":
                    # Top-level graph completed
                    final_state = event.get("data", {}).get("output")

            if final_state is None:
                # Fallback: invoke once to get the final state
                final_state = await self.workflow.ainvoke(_initial_state(payload))

            _progress[inv_id] = {
                "status":           "COMPLETED",
                "completed_agents": final_state.get("completed_agents", []),
                "errors":           final_state.get("errors", []),
                "completed_at":     final_state.get("completed_at"),
            }
            _states[inv_id] = final_state

            yield _sse({
                "type":             "workflow_complete",
                "investigation_id": inv_id,
                "result":           _serialisable(final_state),
                "timestamp":        datetime.now(timezone.utc).isoformat(),
            })

        except Exception as exc:
            logger.exception("Streaming workflow failed for investigation %s", inv_id)
            _progress[inv_id] = {"status": "FAILED", "error": str(exc)}
            yield _sse({
                "type":      "error",
                "message":   str(exc),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })

    # ── progress polling ──────────────────────────────────────────────────────

    def get_progress(self, investigation_id: str) -> dict[str, Any] | None:
        return _progress.get(investigation_id)

    def get_state(self, investigation_id: str) -> InvestigationState | None:
        """Return the full investigation state (populated after workflow completes)."""
        return _states.get(investigation_id)

    # ── workflow metadata ─────────────────────────────────────────────────────

    def get_workflow_definition(self) -> dict[str, Any]:
        return {
            "name":  "investigation_pipeline",
            "nodes": PIPELINE_ORDER,
            "edges": [
                [src, dst]
                for src, dst in zip(PIPELINE_ORDER, PIPELINE_ORDER[1:])
            ] + [[PIPELINE_ORDER[-1], "END"]],
        }


def _serialisable(state: Any) -> Any:
    """Recursively make a state object JSON-serialisable."""
    if isinstance(state, dict):
        return {k: _serialisable(v) for k, v in state.items()}
    if isinstance(state, list):
        return [_serialisable(i) for i in state]
    return state


investigation_executor = InvestigationExecutor()
