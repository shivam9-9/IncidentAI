"""
InvestigationSnapshotStore — persists completed MultiAgentState snapshots
so investigations can be replayed or compared.

Design:
- After a successful investigation, the executor calls ``save()``.
- Snapshots are kept in memory (bounded to MAX_SNAPSHOTS) and can be
  serialized to/from JSON for optional DB persistence.
- The replay service loads a snapshot and re-feeds it into a new
  investigation via the executor with ``mode="replay"``.
"""
from __future__ import annotations

import json
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class InvestigationSnapshot(BaseModel):
    """Immutable snapshot of a completed investigation."""

    snapshot_id: str
    investigation_id: str
    incident_title: str
    severity: str
    service_name: str
    tenant_id: str | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # Core state captured for replay
    raw_logs: list[dict]    = Field(default_factory=list)
    raw_metrics: list[dict] = Field(default_factory=list)
    incident_analysis: dict = Field(default_factory=dict)
    log_analysis: dict      = Field(default_factory=dict)
    metrics_analysis: dict  = Field(default_factory=dict)
    db_analysis: dict       = Field(default_factory=dict)
    root_cause_analysis: dict = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)
    rca_report: dict          = Field(default_factory=dict)
    agent_notes: list[dict]   = Field(default_factory=list)
    findings: list[dict]      = Field(default_factory=list)
    completed_agents: list[str] = Field(default_factory=list)
    human_approval_status: str | None = None
    confidence_scores: dict[str, float] = Field(default_factory=dict)

    model_config = {"frozen": True}

    def to_replay_input(self) -> dict[str, Any]:
        """Build the initial state dict for a replay run."""
        return {
            "investigation_id": f"replay-{self.investigation_id}-{int(datetime.now(timezone.utc).timestamp())}",
            "incident_title":   self.incident_title,
            "severity":         self.severity,
            "service_name":     self.service_name,
            "raw_logs":         list(self.raw_logs),
            "raw_metrics":      list(self.raw_metrics),
            "_replay_of":       self.investigation_id,
            "_snapshot_id":     self.snapshot_id,
        }


class InvestigationSnapshotStore:
    """
    In-memory LRU store for investigation snapshots.

    Thread-safe enough for CPython (GIL-protected dict mutations).
    Snapshots are keyed by investigation_id.
    """

    MAX_SNAPSHOTS = 1_000

    def __init__(self) -> None:
        self._store: OrderedDict[str, InvestigationSnapshot] = OrderedDict()

    # ── Write ─────────────────────────────────────────────────────────────────

    def save(self, investigation_id: str, state: dict[str, Any],
             tenant_id: str | None = None) -> InvestigationSnapshot:
        """Capture a completed state dict as an immutable snapshot."""
        import uuid as _uuid

        # Extract confidence scores from analysis dicts
        confidence_scores: dict[str, float] = {}
        for key in ("log_analysis", "metrics_analysis", "root_cause_analysis"):
            d = state.get(key) or {}
            if isinstance(d, dict) and "confidence" in d:
                confidence_scores[key] = float(d["confidence"])

        snapshot = InvestigationSnapshot(
            snapshot_id=str(_uuid.uuid4()),
            investigation_id=investigation_id,
            incident_title=state.get("incident_title", "Unknown"),
            severity=state.get("severity", "UNKNOWN"),
            service_name=state.get("service_name", "unknown"),
            tenant_id=tenant_id,
            raw_logs=state.get("raw_logs") or [],
            raw_metrics=state.get("raw_metrics") or [],
            incident_analysis=state.get("incident_analysis") or {},
            log_analysis=state.get("log_analysis") or {},
            metrics_analysis=state.get("metrics_analysis") or {},
            db_analysis=state.get("db_analysis") or {},
            root_cause_analysis=state.get("root_cause_analysis") or {},
            recommendations=state.get("recommendations") or [],
            rca_report=state.get("rca_report") or {},
            agent_notes=state.get("agent_notes") or [],
            findings=state.get("findings") or [],
            completed_agents=state.get("completed_agents") or [],
            human_approval_status=state.get("human_approval_status"),
            confidence_scores=confidence_scores,
        )

        self._evict_if_needed()
        self._store[investigation_id] = snapshot
        self._store.move_to_end(investigation_id)
        return snapshot

    # ── Read ──────────────────────────────────────────────────────────────────

    def get(self, investigation_id: str) -> InvestigationSnapshot | None:
        snap = self._store.get(investigation_id)
        if snap:
            self._store.move_to_end(investigation_id)
        return snap

    def list_all(self, tenant_id: str | None = None) -> list[dict[str, Any]]:
        snaps = list(reversed(list(self._store.values())))
        if tenant_id:
            snaps = [s for s in snaps if s.tenant_id == tenant_id]
        return [self._summary(s) for s in snaps]

    def delete(self, investigation_id: str) -> bool:
        return self._store.pop(investigation_id, None) is not None

    def clear(self) -> None:
        self._store.clear()

    def export_json(self, investigation_id: str) -> str | None:
        snap = self.get(investigation_id)
        return snap.model_dump_json(indent=2) if snap else None

    # ── Internal ──────────────────────────────────────────────────────────────

    def _evict_if_needed(self) -> None:
        while len(self._store) >= self.MAX_SNAPSHOTS:
            self._store.popitem(last=False)

    @staticmethod
    def _summary(snap: InvestigationSnapshot) -> dict[str, Any]:
        return {
            "snapshot_id":       snap.snapshot_id,
            "investigation_id":  snap.investigation_id,
            "incident_title":    snap.incident_title,
            "severity":          snap.severity,
            "service_name":      snap.service_name,
            "tenant_id":         snap.tenant_id,
            "created_at":        snap.created_at,
            "completed_agents":  snap.completed_agents,
            "confidence_scores": snap.confidence_scores,
            "has_rca_report":    bool(snap.rca_report),
        }


# Module-level singleton
snapshot_store = InvestigationSnapshotStore()
