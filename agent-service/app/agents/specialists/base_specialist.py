"""
BaseSpecialist — base class for all v2 multi-agent specialist nodes.

Differences from v1 BaseAgent
───────────────────────────────
* Reads / writes ``agent_memories`` via the InvestigationMemoryStore singleton.
* Publishes ``AgentNote`` objects for cross-agent communication.
* Reads notes addressed to it before executing.
* Provides ``_notes_for_me`` and ``_post_note`` helpers.
* ``run()`` returns a partial ``MultiAgentState`` dict rather than
  ``InvestigationState`` — compatible with the new ``StateGraph``.
"""

from __future__ import annotations

import logging
import time
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from app.llm.provider import get_llm_client
from app.reasoning import StepType, reasoning_tracker
from app.workflows.multi_agent.memory import agent_memory
from app.workflows.multi_agent.state import (
    AgentError,
    AgentFinding,
    AgentNote,
    MultiAgentState,
    get_notes_for,
)

logger = logging.getLogger(__name__)


class BaseSpecialist(ABC):
    """Abstract base class for all multi-agent workflow specialists."""

    #: Override in each subclass
    name: str = "base_specialist"

    def __init__(self) -> None:
        self.llm = get_llm_client()

    # ── lifecycle ──────────────────────────────────────────────────────────

    def run(self, state: MultiAgentState) -> dict:
        """
        Execute this specialist and return a partial state update.

        Wraps ``_execute()`` with timing, error handling, memory persistence,
        and completed-agents tracking.
        """
        inv_id = state.get("investigation_id", "unknown")
        t0 = time.monotonic()

        # load working memory before execution
        memory = agent_memory.get_working(inv_id, self.name)

        logger.info("[%s] starting — investigation=%s", self.name, inv_id)
        reasoning_tracker.observe(
            inv_id, self.name,
            f"{self.name} starting",
            f"Investigation phase: {state.get('investigation_phase', 'unknown')}",
        )

        try:
            notes_for_me = get_notes_for(state, self.name)
            if notes_for_me:
                reasoning_tracker.observe(
                    inv_id, self.name,
                    f"Received {len(notes_for_me)} note(s) from peers",
                    self._notes_summary(notes_for_me),
                )
            result = self._execute(state, memory, notes_for_me)
        except Exception as exc:  # noqa: BLE001
            logger.exception("[%s] failed: %s", self.name, exc)
            duration_ms = int((time.monotonic() - t0) * 1000)
            reasoning_tracker.error(inv_id, self.name, str(exc))
            reasoning_tracker.fail(inv_id, self.name)
            err: AgentError = {
                "agent_name": self.name,
                "error": str(exc),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            return {
                "errors": [err],
                "completed_agents": [self.name],
                "current_agent": "",
            }

        duration_ms = int((time.monotonic() - t0) * 1000)
        logger.info("[%s] done — %d ms", self.name, duration_ms)
        reasoning_tracker.complete(inv_id, self.name, total_duration_ms=duration_ms)

        # Persist working memory update if specialist stored anything
        updated_memory = result.pop("_memory_update", None)
        if updated_memory and isinstance(updated_memory, dict):
            agent_memory.update_working(inv_id, self.name, updated_memory)

        # Attach standard tracking fields
        result.setdefault("completed_agents", [self.name])
        result.setdefault("current_agent", "")

        return result

    @abstractmethod
    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        """
        Core specialist logic.  Must return a partial ``MultiAgentState`` dict.

        Special convention:  if the specialist wants to persist data to
        ``agent_memory``, it should add a ``"_memory_update"`` key to the
        returned dict.  ``run()`` will strip it before returning the state update.
        """

    # ── helpers ────────────────────────────────────────────────────────────

    @staticmethod
    def _post_note(
        from_agent: str,
        to_agent: str,
        content: str,
        note_type: str = "FINDING",
        priority: str = "MEDIUM",
        metadata: dict | None = None,
    ) -> AgentNote:
        """Create an AgentNote ready to be included in the state update."""
        return AgentNote(
            id=str(uuid.uuid4()),
            from_agent=from_agent,
            to_agent=to_agent,
            content=content,
            note_type=note_type,
            priority=priority,
            timestamp=datetime.now(timezone.utc).isoformat(),
            metadata=metadata or {},
        )

    @staticmethod
    def _make_finding(
        agent_name: str,
        finding: str,
        confidence: float = 0.5,
        reasoning: str = "",
    ) -> AgentFinding:
        return AgentFinding(
            agent_name=agent_name,
            finding=finding,
            confidence_score=max(0.0, min(1.0, confidence)),
            reasoning=reasoning,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    @staticmethod
    def _confidence(raw: float | int) -> float:
        """Normalise 0-100 integer or 0.0-1.0 float to 0.0-1.0, clamped."""
        f = float(raw)
        if f > 1.0:
            f /= 100.0
        return max(0.0, min(1.0, f))

    @staticmethod
    def _notes_summary(notes: list[AgentNote]) -> str:
        """Format notes as a compact text block for LLM prompts."""
        if not notes:
            return "No notes from other investigators."
        lines = []
        for n in notes:
            priority = n.get("priority", "MEDIUM")
            from_a = n.get("from_agent", "?")
            content = n.get("content", "")
            lines.append(f"[{priority}] {from_a}: {content}")
        return "\n".join(lines)
