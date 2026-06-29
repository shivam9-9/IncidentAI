"""
ReplayService — replays a past investigation against fresh agent logic.

Replay use-cases:
1. Regression testing — verify a bug fix doesn't change the RCA.
2. Audit review — reproduce the exact steps the system took.
3. Prompt tuning — replay with different LLM settings.

Implementation:
- Loads the snapshot from ``snapshot_store``.
- Extracts ``raw_logs`` and ``raw_metrics`` (the only inputs needed).
- Calls ``MultiAgentExecutor.execute()`` with those inputs and marks the
  investigation as a replay (``_replay_of`` field in state).
- Returns the new investigation ID for polling.
"""
from __future__ import annotations

import logging
from typing import Any

from .store import snapshot_store, InvestigationSnapshot

logger = logging.getLogger(__name__)


class ReplayService:

    def replay_sync(self, investigation_id: str) -> dict[str, Any]:
        """
        Synchronously replay a past investigation and return the new result.

        Uses the stored raw logs/metrics as input — agents will re-run
        their full analysis pipeline against the same evidence.
        """
        # Import here to avoid circular imports at module load
        from app.services.multi_agent_executor import multi_agent_executor  # noqa: PLC0415

        snap = self._require(investigation_id)
        replay_input = snap.to_replay_input()

        logger.info(
            "Replaying investigation %s → new id %s",
            investigation_id, replay_input["investigation_id"],
        )

        final_state = multi_agent_executor.execute(replay_input)

        # Save the replay result as its own snapshot
        new_inv_id = replay_input["investigation_id"]
        snapshot_store.save(new_inv_id, final_state)

        return {
            "original_investigation_id": investigation_id,
            "replay_investigation_id":   new_inv_id,
            "status":                    "completed",
            "state":                     final_state,
        }

    def replay_async(self, investigation_id: str) -> str:
        """
        Start an async background replay.  Returns the new investigation ID.
        Call ``/api/v2/investigations/{new_id}/status`` to poll.
        """
        from app.services.multi_agent_executor import multi_agent_executor  # noqa: PLC0415

        snap = self._require(investigation_id)
        replay_input = snap.to_replay_input()
        new_inv_id = replay_input["investigation_id"]

        logger.info("Starting async replay %s → %s", investigation_id, new_inv_id)
        multi_agent_executor.start(replay_input)
        return new_inv_id

    def diff(self, inv_id_a: str, inv_id_b: str) -> dict[str, Any]:
        """
        Compare root cause and confidence between two investigation snapshots.
        Useful for verifying that a code change didn't regress the RCA.
        """
        snap_a = self._require(inv_id_a)
        snap_b = self._require(inv_id_b)

        rca_a = snap_a.root_cause_analysis
        rca_b = snap_b.root_cause_analysis

        return {
            "investigation_a": inv_id_a,
            "investigation_b": inv_id_b,
            "root_cause_match": (
                rca_a.get("primary_cause", "").lower()
                == rca_b.get("primary_cause", "").lower()
            ),
            "confidence_delta": (
                float(rca_b.get("confidence", 0)) - float(rca_a.get("confidence", 0))
            ),
            "agents_a": snap_a.completed_agents,
            "agents_b": snap_b.completed_agents,
            "a": {
                "primary_cause": rca_a.get("primary_cause"),
                "confidence":    rca_a.get("confidence"),
            },
            "b": {
                "primary_cause": rca_b.get("primary_cause"),
                "confidence":    rca_b.get("confidence"),
            },
        }

    def _require(self, investigation_id: str) -> InvestigationSnapshot:
        snap = snapshot_store.get(investigation_id)
        if snap is None:
            raise ValueError(f"No snapshot found for investigation {investigation_id!r}")
        return snap


# Module-level singleton
replay_service = ReplayService()
