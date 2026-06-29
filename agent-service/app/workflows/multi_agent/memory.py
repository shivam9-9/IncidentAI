"""
Agent memory layer for the multi-agent investigation workflow.

Two memory tiers
─────────────────
1. WorkingMemory  — lightweight per-investigation key/value store backed by
   LangGraph's ``InMemoryStore``.  Each agent reads/writes its own namespace.
   Data is scoped to a single investigation thread and does not survive process
   restarts (acceptable for incident response workflows).

2. EpisodicMemory — stores condensed "lessons" from completed investigations so
   future agents can recall what patterns have been seen before.  Backed by the
   same ``InMemoryStore`` under a global namespace.  Items are capped at
   ``MAX_EPISODES`` per category to keep memory bounded.

Usage inside a specialist node
───────────────────────────────
    from app.workflows.multi_agent.memory import agent_memory

    # read working memory from this investigation
    items = agent_memory.get_working(investigation_id, "log_investigator")

    # write working memory
    agent_memory.put_working(investigation_id, "log_investigator", {
        "key_patterns": ["OOM", "DB timeout"],
        "first_error_ts": "2024-01-01T00:00:00Z",
    })

    # recall similar episodes from past investigations
    episodes = agent_memory.recall_episodes("log_investigator", limit=3)

    # save this investigation's outcome for future recall
    agent_memory.save_episode("log_investigator", {
        "incident_type": "database_overload",
        "root_cause": "missing index on payments table",
        "key_patterns": ["slow_query", "lock_contention"],
    })
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from langgraph.store.memory import InMemoryStore

logger = logging.getLogger(__name__)

MAX_EPISODES = 50  # cap per-category episode list


class _AgentMemory:
    """Singleton in-process memory store wrapping LangGraph ``InMemoryStore``."""

    def __init__(self) -> None:
        self._store = InMemoryStore()

    # ── working memory (scoped to one investigation) ───────────────────────

    def get_working(self, investigation_id: str, agent_name: str) -> dict[str, Any]:
        """Return the working-memory dict for this agent in this investigation."""
        ns = ("working", investigation_id, agent_name)
        results = self._store.search(ns)
        if not results:
            return {}
        # Items are stored with key "data"; merge all items
        merged: dict[str, Any] = {}
        for item in results:
            if isinstance(item.value, dict):
                merged.update(item.value)
        return merged

    def put_working(
        self,
        investigation_id: str,
        agent_name: str,
        data: dict[str, Any],
    ) -> None:
        """Write / update working memory for this agent."""
        ns = ("working", investigation_id, agent_name)
        self._store.put(ns, "data", data)

    def update_working(
        self,
        investigation_id: str,
        agent_name: str,
        data: dict[str, Any],
    ) -> None:
        """Merge ``data`` into existing working memory."""
        existing = self.get_working(investigation_id, agent_name)
        existing.update(data)
        self.put_working(investigation_id, agent_name, existing)

    # ── episodic memory (cross-investigation lessons) ──────────────────────

    def recall_episodes(
        self,
        agent_name: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Return the most recent ``limit`` episodes for this agent category."""
        ns = ("episodes", agent_name)
        results = self._store.search(ns)
        episodes = [
            item.value for item in results
            if isinstance(item.value, dict)
        ]
        # Sort newest-first (they have a ``ts`` key)
        episodes.sort(key=lambda e: e.get("ts", ""), reverse=True)
        return episodes[:limit]

    def save_episode(self, agent_name: str, data: dict[str, Any]) -> None:
        """Persist a condensed episode for future recall."""
        ns = ("episodes", agent_name)
        episode = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "id": str(uuid.uuid4()),
            **data,
        }
        self._store.put(ns, episode["id"], episode)

        # Evict oldest if over cap
        try:
            all_items = self._store.search(ns)
            if len(all_items) > MAX_EPISODES:
                sorted_items = sorted(
                    all_items,
                    key=lambda i: i.value.get("ts", "") if isinstance(i.value, dict) else "",
                )
                for old in sorted_items[: len(all_items) - MAX_EPISODES]:
                    self._store.delete(ns, old.key)
        except Exception:
            pass  # eviction is best-effort

    # ── investigation summary (written at the end) ─────────────────────────

    def save_investigation_summary(
        self,
        investigation_id: str,
        summary: dict[str, Any],
    ) -> None:
        """Store the condensed outcome of a completed investigation."""
        ns = ("investigation_summaries",)
        self._store.put(ns, investigation_id, {
            "ts": datetime.now(timezone.utc).isoformat(),
            "investigation_id": investigation_id,
            **summary,
        })

    def get_investigation_summary(
        self, investigation_id: str
    ) -> dict[str, Any] | None:
        ns = ("investigation_summaries",)
        results = self._store.search(ns)
        for item in results:
            if item.key == investigation_id:
                return item.value if isinstance(item.value, dict) else None
        return None

    def list_investigation_summaries(self, limit: int = 20) -> list[dict[str, Any]]:
        ns = ("investigation_summaries",)
        results = self._store.search(ns)
        summaries = [
            item.value for item in results if isinstance(item.value, dict)
        ]
        summaries.sort(key=lambda s: s.get("ts", ""), reverse=True)
        return summaries[:limit]


# ── module-level singleton ─────────────────────────────────────────────────
agent_memory = _AgentMemory()
