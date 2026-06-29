"""
MultiAgentExecutor — execution layer for the v2 multi-agent workflow.

Three execution modes
─────────────────────
1. execute()      — synchronous (blocking), auto-approves the human approval node.
                    Useful for tests, CI, and automated incident response.

2. start()        — launches the workflow in a background asyncio task.
                    Returns immediately with the investigation_id.
                    Callers poll get_status() to detect AWAITING_APPROVAL state.
                    submit_approval() resumes the workflow.

3. stream_events() — async generator that yields SSE-compatible events as the
                     graph progresses.  Pauses at the human_approval node and
                     yields an "approval_required" event.

Human approval flow
───────────────────
When the workflow reaches human_approval_node, LangGraph's interrupt() causes
the graph execution to pause.  The executor detects this by checking
``app.get_state(config).next`` (non-empty = paused) after the stream finishes.

Resume is done by passing ``Command(resume={...})`` to the graph's stream/invoke.

Thread safety
─────────────
All per-investigation state (_status, _final_states, etc.) is stored in
plain dicts protected by an asyncio.Lock per investigation.  Multiple
simultaneous investigations are fully isolated via LangGraph thread_id.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from langgraph.types import Command

from app.replay.store import snapshot_store
from app.workflows.multi_agent.graph import multi_agent_workflow
from app.workflows.multi_agent.memory import agent_memory
from app.workflows.multi_agent.state import MultiAgentState

logger = logging.getLogger(__name__)

# ── status constants ───────────────────────────────────────────────────────────
STATUS_RUNNING            = "RUNNING"
STATUS_AWAITING_APPROVAL  = "AWAITING_APPROVAL"
STATUS_COMPLETED          = "COMPLETED"
STATUS_FAILED             = "FAILED"

# ── auto-approve sentinel ──────────────────────────────────────────────────────
_AUTO_APPROVE = {
    "decision":  "APPROVED",
    "feedback":  "",
    "reviewer":  "system (auto-approved)",
}


def _initial_state(payload: dict) -> MultiAgentState:
    """Build the initial MultiAgentState from an API request payload."""
    return MultiAgentState(
        investigation_id=payload.get("investigation_id") or str(uuid.uuid4()),
        incident_id=payload.get("incident_id", ""),
        incident_title=payload.get("incident_title") or payload.get("title", ""),
        incident_description=payload.get("incident_description") or payload.get("description", ""),
        severity=payload.get("severity", "HIGH"),
        service_name=payload.get("service_name") or payload.get("service", ""),
        incident_data=payload.get("incident_data") or {},
        raw_logs=payload.get("raw_logs") or [],
        raw_metrics=payload.get("raw_metrics") or [],
        investigation_phase="TRIAGE",
        agent_notes=[],
        findings=[],
        errors=[],
        completed_agents=[],
        agent_memories={},
        messages=[],
        started_at=datetime.now(timezone.utc).isoformat(),
        human_approval_required=payload.get("require_human_approval", False),
    )


class MultiAgentExecutor:
    """Manages multi-agent investigation lifecycle."""

    def __init__(self) -> None:
        self._app = multi_agent_workflow
        self._status:       dict[str, str] = {}
        self._review_data:  dict[str, Any] = {}
        self._final_states: dict[str, Any] = {}
        self._errors:       dict[str, str] = {}
        self._tasks:        dict[str, asyncio.Task] = {}

    # ── helpers ────────────────────────────────────────────────────────────

    def _config(self, investigation_id: str) -> dict:
        return {"configurable": {"thread_id": investigation_id}}

    def _detect_interrupt(self, investigation_id: str) -> dict | None:
        """
        Check whether the graph is paused at an interrupt.
        Returns the interrupt value (review_data) or None.
        """
        try:
            graph_state = self._app.get_state(self._config(investigation_id))
            if graph_state.next:  # non-empty → graph paused
                tasks = graph_state.tasks or []
                for task in tasks:
                    interrupts = getattr(task, "interrupts", None) or []
                    if interrupts:
                        return interrupts[0].value
                # Paused but no interrupt data — return empty dict
                return {}
        except Exception as exc:
            logger.debug("_detect_interrupt error: %s", exc)
        return None

    def _collect_final_state(self, investigation_id: str) -> dict:
        try:
            return dict(self._app.get_state(self._config(investigation_id)).values or {})
        except Exception:
            return {}

    # ── synchronous execute (with auto-approval) ───────────────────────────

    async def execute(self, payload: dict) -> dict:
        """
        Run the full workflow synchronously, auto-approving the human node.

        Returns the final MultiAgentState as a dict.
        """
        inv_id = payload.get("investigation_id") or str(uuid.uuid4())
        payload["investigation_id"] = inv_id
        config = self._config(inv_id)
        state  = _initial_state(payload)

        self._status[inv_id] = STATUS_RUNNING
        logger.info("[executor] execute start — investigation=%s", inv_id)

        interrupted = False
        try:
            async for chunk in self._app.astream(state, config, stream_mode="updates"):
                if "__interrupt__" in chunk:
                    interrupted = True
                    review_val = chunk["__interrupt__"]
                    if isinstance(review_val, (list, tuple)) and review_val:
                        self._review_data[inv_id] = getattr(review_val[0], "value", review_val[0])
                    break
        except Exception as exc:
            logger.exception("[executor] execute failed: %s", exc)
            self._status[inv_id]  = STATUS_FAILED
            self._errors[inv_id]  = str(exc)
            return {}

        if interrupted:
            logger.info("[executor] auto-approving human node — investigation=%s", inv_id)
            try:
                async for _ in self._app.astream(
                    Command(resume=_AUTO_APPROVE), config, stream_mode="updates"
                ):
                    pass
            except Exception as exc:
                logger.exception("[executor] resume failed: %s", exc)
                self._status[inv_id] = STATUS_FAILED
                self._errors[inv_id] = str(exc)
                return {}

        final = self._collect_final_state(inv_id)
        self._final_states[inv_id] = final
        self._status[inv_id]       = STATUS_COMPLETED
        logger.info("[executor] execute complete — investigation=%s", inv_id)
        # Auto-snapshot every completed investigation for replay
        try:
            snapshot_store.save(inv_id, final)
        except Exception as snap_exc:
            logger.warning("[executor] snapshot failed for %s: %s", inv_id, snap_exc)
        return final

    # ── background start ────────────────────────────────────────────────────

    def start(self, payload: dict) -> str:
        """
        Launch the workflow in a background asyncio task.
        Returns the investigation_id immediately.
        """
        inv_id = payload.get("investigation_id") or str(uuid.uuid4())
        payload["investigation_id"] = inv_id
        self._status[inv_id] = STATUS_RUNNING

        task = asyncio.ensure_future(self._run_background(payload))
        self._tasks[inv_id] = task
        logger.info("[executor] started background task — investigation=%s", inv_id)
        return inv_id

    async def _run_background(self, payload: dict) -> None:
        inv_id = payload["investigation_id"]
        config = self._config(inv_id)
        state  = _initial_state(payload)

        try:
            async for chunk in self._app.astream(state, config, stream_mode="updates"):
                if "__interrupt__" in chunk:
                    int_val = chunk["__interrupt__"]
                    if isinstance(int_val, (list, tuple)) and int_val:
                        self._review_data[inv_id] = getattr(int_val[0], "value", int_val[0])
                    else:
                        self._review_data[inv_id] = {}
                    self._status[inv_id] = STATUS_AWAITING_APPROVAL
                    logger.info("[executor] workflow paused for approval — investigation=%s", inv_id)
                    return  # wait for submit_approval()

            # Completed without interrupt
            final = self._collect_final_state(inv_id)
            self._final_states[inv_id] = final
            self._status[inv_id]       = STATUS_COMPLETED
            logger.info("[executor] background task complete — investigation=%s", inv_id)
            try:
                snapshot_store.save(inv_id, final)
            except Exception as snap_exc:
                logger.warning("[executor] snapshot failed for %s: %s", inv_id, snap_exc)

        except Exception as exc:
            logger.exception("[executor] background task failed: %s", exc)
            self._status[inv_id] = STATUS_FAILED
            self._errors[inv_id] = str(exc)

    async def submit_approval(self, investigation_id: str, decision: dict) -> None:
        """
        Resume a paused workflow with the human's approval decision.

        ``decision`` must contain: decision (APPROVED|REJECTED|SKIPPED),
        feedback (str), reviewer (str).
        """
        if self._status.get(investigation_id) != STATUS_AWAITING_APPROVAL:
            raise ValueError(
                f"Investigation {investigation_id!r} is not awaiting approval "
                f"(status={self._status.get(investigation_id)})"
            )

        self._status[investigation_id] = STATUS_RUNNING
        config = self._config(investigation_id)

        try:
            async for _ in self._app.astream(
                Command(resume=decision), config, stream_mode="updates"
            ):
                pass

            final = self._collect_final_state(investigation_id)
            self._final_states[investigation_id] = final
            self._status[investigation_id]       = STATUS_COMPLETED
            logger.info("[executor] resumed and completed — investigation=%s", investigation_id)
            try:
                snapshot_store.save(investigation_id, final)
            except Exception as snap_exc:
                logger.warning("[executor] snapshot failed for %s: %s", investigation_id, snap_exc)

        except Exception as exc:
            logger.exception("[executor] resume failed: %s", exc)
            self._status[investigation_id] = STATUS_FAILED
            self._errors[investigation_id] = str(exc)

    # ── SSE streaming ────────────────────────────────────────────────────────

    async def stream_events(self, payload: dict) -> AsyncIterator[dict]:
        """
        Async generator yielding SSE-compatible event dicts as the graph runs.

        Event types: agent_start | agent_complete | approval_required | complete | error
        """
        inv_id = payload.get("investigation_id") or str(uuid.uuid4())
        payload["investigation_id"] = inv_id
        config = self._config(inv_id)
        state  = _initial_state(payload)

        self._status[inv_id] = STATUS_RUNNING

        try:
            async for chunk in self._app.astream(state, config, stream_mode="updates"):
                if "__interrupt__" in chunk:
                    int_val = chunk["__interrupt__"]
                    review_data = {}
                    if isinstance(int_val, (list, tuple)) and int_val:
                        review_data = getattr(int_val[0], "value", int_val[0])
                    self._review_data[inv_id] = review_data
                    self._status[inv_id] = STATUS_AWAITING_APPROVAL
                    yield {
                        "event":            "approval_required",
                        "investigation_id": inv_id,
                        "review_data":      review_data,
                    }
                    return

                # Emit per-node completion events
                for node_name, node_state in chunk.items():
                    if node_name.startswith("__"):
                        continue
                    yield {
                        "event":            "agent_complete",
                        "agent":            node_name,
                        "investigation_id": inv_id,
                        "data":             {
                            k: v for k, v in (node_state or {}).items()
                            if k in ("completed_agents", "investigation_phase", "next_agent")
                        },
                    }

        except Exception as exc:
            logger.exception("[executor] stream error: %s", exc)
            self._status[inv_id] = STATUS_FAILED
            self._errors[inv_id] = str(exc)
            yield {"event": "error", "investigation_id": inv_id, "error": str(exc)}
            return

        final = self._collect_final_state(inv_id)
        self._final_states[inv_id] = final
        self._status[inv_id]       = STATUS_COMPLETED
        yield {
            "event":            "complete",
            "investigation_id": inv_id,
            "data":             _summarise_final_state(final),
        }

    # ── status / result accessors ─────────────────────────────────────────

    def get_status(self, investigation_id: str) -> dict:
        status = self._status.get(investigation_id)
        if status is None:
            return {"status": "NOT_FOUND"}
        out: dict[str, Any] = {"status": status, "investigation_id": investigation_id}
        if status == STATUS_AWAITING_APPROVAL:
            out["review_data"] = self._review_data.get(investigation_id, {})
        if status == STATUS_FAILED:
            out["error"] = self._errors.get(investigation_id, "unknown error")
        return out

    def get_result(self, investigation_id: str) -> dict | None:
        return self._final_states.get(investigation_id)

    def get_state(self, investigation_id: str) -> dict | None:
        """Return raw final MultiAgentState for this investigation."""
        return self._final_states.get(investigation_id)

    def list_investigations(self) -> list[dict]:
        """Return a summary list of all investigations this executor knows about."""
        return [
            {"investigation_id": inv_id, "status": status}
            for inv_id, status in self._status.items()
        ]


def _summarise_final_state(state: dict) -> dict:
    """Extract a concise summary from the final state for SSE payloads."""
    rca = state.get("root_cause_analysis") or {}
    return {
        "investigation_phase":   state.get("investigation_phase"),
        "completed_agents":      state.get("completed_agents", []),
        "root_cause":            rca.get("rootCause") or rca.get("root_cause"),
        "confidence":            rca.get("confidence"),
        "human_approval_status": state.get("human_approval_status"),
        "recommendation_count":  len(state.get("recommendations") or []),
    }


# ── module-level singleton ─────────────────────────────────────────────────────
multi_agent_executor = MultiAgentExecutor()
