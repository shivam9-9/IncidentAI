"""
Production-grade feature endpoints — v2 extension routes.

Exposes:
  /api/v2/reasoning/{investigation_id}          — Agent Reasoning Viewer
  /api/v2/replay                                — Investigation Replay
  /api/v2/confidence/{investigation_id}         — Confidence Scores
  /api/v2/snapshots                             — Investigation Snapshots
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.reasoning import reasoning_tracker
from app.replay import snapshot_store, replay_service

logger = logging.getLogger(__name__)

router_features = APIRouter(prefix="/api/v2", tags=["Advanced Features"])


# ── Reasoning Viewer ──────────────────────────────────────────────────────────

@router_features.get(
    "/reasoning/{investigation_id}",
    summary="Get full agent reasoning traces for an investigation",
)
def get_reasoning(investigation_id: str) -> dict[str, Any]:
    """Returns all agent reasoning steps for the given investigation."""
    traces = reasoning_tracker.get_all_traces(investigation_id)
    if not traces:
        raise HTTPException(status_code=404, detail="No reasoning traces found")
    return {
        "investigation_id": investigation_id,
        "agent_count":      len(traces),
        "agents":           {
            name: trace.model_dump()
            for name, trace in traces.items()
        },
    }


@router_features.get(
    "/reasoning/{investigation_id}/agents/{agent_name}",
    summary="Get reasoning trace for a specific agent",
)
def get_agent_reasoning(investigation_id: str, agent_name: str) -> dict[str, Any]:
    trace = reasoning_tracker.get_trace(investigation_id, agent_name)
    if trace is None:
        raise HTTPException(status_code=404, detail=f"No trace for agent {agent_name!r}")
    return trace.model_dump()


@router_features.get(
    "/reasoning/{investigation_id}/summary",
    summary="Get reasoning summary (step counts + confidence per agent)",
)
def get_reasoning_summary(investigation_id: str) -> dict[str, Any]:
    summary = reasoning_tracker.get_investigation_summary(investigation_id)
    if not summary:
        raise HTTPException(status_code=404, detail="No reasoning traces found")
    return {
        "investigation_id": investigation_id,
        "agents":           summary,
        "total_agents":     len(summary),
    }


@router_features.get(
    "/reasoning",
    summary="List all investigations that have reasoning traces",
)
def list_reasoning_investigations() -> dict[str, Any]:
    return {"investigations": reasoning_tracker.list_investigations()}


# ── Confidence Scores ─────────────────────────────────────────────────────────

@router_features.get(
    "/confidence/{investigation_id}",
    summary="Get confidence scores for each analysis phase",
)
def get_confidence_scores(investigation_id: str) -> dict[str, Any]:
    """
    Aggregates confidence scores from:
    - Each agent's reasoning trace (``final_confidence``)
    - The stored snapshot's per-phase confidence values
    """
    snap = snapshot_store.get(investigation_id)
    traces = reasoning_tracker.get_all_traces(investigation_id)

    if snap is None and not traces:
        raise HTTPException(status_code=404, detail="Investigation not found")

    # Scores from snapshot
    phase_scores: dict[str, Any] = {}
    if snap:
        phase_scores = dict(snap.confidence_scores)
        rca = snap.root_cause_analysis
        if isinstance(rca, dict) and "confidence" in rca:
            phase_scores["overall"] = float(rca["confidence"])

    # Scores from live reasoning traces
    agent_scores = {
        name: trace.final_confidence
        for name, trace in traces.items()
        if trace.final_confidence is not None
    }

    overall = phase_scores.get("overall") or (
        sum(agent_scores.values()) / len(agent_scores) if agent_scores else None
    )

    return {
        "investigation_id": investigation_id,
        "overall_confidence": overall,
        "phase_scores":       phase_scores,
        "agent_scores":       agent_scores,
        "interpretation": _interpret_confidence(overall),
    }


def _interpret_confidence(score: float | None) -> str:
    if score is None:
        return "unknown"
    if score >= 0.85:
        return "high — root cause is well-supported by evidence"
    if score >= 0.65:
        return "medium — probable root cause, some uncertainty remains"
    if score >= 0.40:
        return "low — hypothesis needs more evidence"
    return "very-low — treat as speculation, manual review recommended"


# ── Investigation Snapshots ───────────────────────────────────────────────────

@router_features.get(
    "/snapshots",
    summary="List all stored investigation snapshots",
)
def list_snapshots(tenant_id: str | None = Query(default=None)) -> dict[str, Any]:
    snapshots = snapshot_store.list_all(tenant_id=tenant_id)
    return {"count": len(snapshots), "snapshots": snapshots}


@router_features.get(
    "/snapshots/{investigation_id}",
    summary="Get full snapshot for an investigation",
)
def get_snapshot(investigation_id: str) -> dict[str, Any]:
    snap = snapshot_store.get(investigation_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return snap.model_dump()


@router_features.delete(
    "/snapshots/{investigation_id}",
    summary="Delete a snapshot",
)
def delete_snapshot(investigation_id: str) -> dict[str, str]:
    deleted = snapshot_store.delete(investigation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return {"status": "deleted", "investigation_id": investigation_id}


# ── Investigation Replay ──────────────────────────────────────────────────────

class ReplayRequest(BaseModel):
    investigation_id: str
    mode: str = "sync"   # "sync" | "async"


@router_features.post(
    "/replay",
    summary="Replay a past investigation with current agent logic",
)
def replay_investigation(req: ReplayRequest) -> dict[str, Any]:
    """
    Loads the stored snapshot for ``investigation_id`` and re-runs
    the multi-agent workflow against the same raw evidence.

    ``mode=sync``  — blocks until complete and returns the full result.
    ``mode=async`` — starts in the background, returns a new investigation ID.
    """
    try:
        if req.mode == "async":
            new_id = replay_service.replay_async(req.investigation_id)
            return {
                "status": "started",
                "replay_investigation_id": new_id,
                "poll_url": f"/api/v2/investigations/{new_id}/status",
            }
        else:
            return replay_service.replay_sync(req.investigation_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Replay failed for %s", req.investigation_id)
        raise HTTPException(status_code=500, detail=f"Replay failed: {exc}") from exc


@router_features.get(
    "/replay/diff",
    summary="Compare root causes between two investigations",
)
def diff_investigations(
    investigation_a: str = Query(...),
    investigation_b: str = Query(...),
) -> dict[str, Any]:
    try:
        return replay_service.diff(investigation_a, investigation_b)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ── Audit Log (agent-service side) ────────────────────────────────────────────

_audit_log: list[dict[str, Any]] = []


def _append_audit(action: str, resource_id: str, details: dict) -> None:
    """Called by executor after key events."""
    from datetime import datetime, timezone
    _audit_log.append({
        "timestamp":   datetime.now(timezone.utc).isoformat(),
        "action":      action,
        "resource_id": resource_id,
        "details":     details,
    })
    if len(_audit_log) > 10_000:
        _audit_log.pop(0)


@router_features.get(
    "/audit",
    summary="Agent-service side audit log (investigation lifecycle events)",
)
def get_audit_log(
    limit: int = Query(default=100, le=1000),
    investigation_id: str | None = Query(default=None),
) -> dict[str, Any]:
    logs = list(reversed(_audit_log))
    if investigation_id:
        logs = [l for l in logs if l.get("resource_id") == investigation_id]
    return {"count": len(logs[:limit]), "logs": logs[:limit]}
