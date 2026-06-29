"""
API Routes v2 — Multi-agent investigation workflow.

Endpoints
──────────
POST /execute               — synchronous, blocking, auto-approves human node
POST /start                 — launch async investigation (returns immediately)
GET  /{id}/status           — poll status; includes review_data when approval pending
POST /{id}/approve          — submit human approval / rejection
GET  /{id}/result           — get final investigation result
GET  /{id}/report/markdown  — download RCA report as Markdown
GET  /{id}/report/pdf       — download RCA report as PDF
GET  /{id}/agents           — list completed agents + notes for an investigation
GET  /memory/episodes       — list recent episodic memories per agent
GET  /memory/investigations  — list investigation summaries
DELETE /memory/episodes     — clear all episodic memory

SSE Streaming
─────────────
POST /stream                — SSE stream of investigation events
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app.services.multi_agent_executor import multi_agent_executor
from app.workflows.multi_agent.memory import agent_memory

logger = logging.getLogger(__name__)

router_v2 = APIRouter(prefix="/api/v2/investigations", tags=["Multi-Agent Workflow (v2)"])


# ── request / response models ─────────────────────────────────────────────────

class StartInvestigationRequest(BaseModel):
    investigation_id:      str  = Field(default_factory=lambda: str(uuid.uuid4()))
    incident_id:           str  = ""
    incident_title:        str  = Field(..., description="Short incident title")
    incident_description:  str  = ""
    severity:              str  = Field("HIGH", description="CRITICAL | HIGH | MEDIUM | LOW")
    service_name:          str  = ""
    incident_data:         dict = Field(default_factory=dict)
    raw_logs:              list = Field(default_factory=list)
    raw_metrics:           list = Field(default_factory=list)
    require_human_approval: bool = Field(
        False,
        description=(
            "When True, workflow pauses at human_approval node and waits for "
            "POST /{id}/approve before generating recommendations."
        ),
    )


class ApprovalRequest(BaseModel):
    decision:  str = Field(..., description="APPROVED | REJECTED | SKIPPED")
    feedback:  str = Field("", description="Free-text reviewer notes")
    reviewer:  str = Field("", description="Reviewer identifier (email / name)")


# ── endpoints ─────────────────────────────────────────────────────────────────

@router_v2.post("/execute", summary="Synchronous investigation (auto-approve)")
async def execute_investigation(req: StartInvestigationRequest) -> dict:
    """
    Run the full multi-agent investigation synchronously.

    The human approval node is auto-approved.  Suitable for automated pipelines,
    testing, and non-interactive environments.
    """
    payload = req.model_dump()
    final_state = await multi_agent_executor.execute(payload)

    if not final_state:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Investigation failed — check agent logs for details.",
        )

    return _state_to_response(final_state)


@router_v2.post(
    "/start",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start async investigation",
)
async def start_investigation(req: StartInvestigationRequest) -> dict:
    """
    Launch the multi-agent investigation in the background.

    Returns immediately with the ``investigation_id``.
    Poll ``GET /{id}/status`` to track progress.  When status is
    ``AWAITING_APPROVAL``, the response includes ``review_data`` for the human
    reviewer.  Submit the decision via ``POST /{id}/approve``.
    """
    payload = req.model_dump()
    inv_id  = multi_agent_executor.start(payload)
    return {
        "investigation_id": inv_id,
        "status":           "RUNNING",
        "message":          "Investigation started. Poll GET /{id}/status for updates.",
    }


@router_v2.get("/{investigation_id}/status", summary="Poll investigation status")
async def get_investigation_status(investigation_id: str) -> dict:
    """
    Return the current status of a background investigation.

    When status is ``AWAITING_APPROVAL``, the response also includes
    ``review_data`` — a summary of the root cause analysis for the human
    reviewer to assess before the remediation phase begins.
    """
    status_info = multi_agent_executor.get_status(investigation_id)
    if status_info.get("status") == "NOT_FOUND":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation {investigation_id!r} not found.",
        )
    return status_info


@router_v2.post("/{investigation_id}/approve", summary="Submit human approval")
async def submit_approval(investigation_id: str, req: ApprovalRequest) -> dict:
    """
    Submit the human reviewer's approval decision.

    The workflow resumes from the human_approval node with the supplied
    ``decision``, ``feedback``, and ``reviewer`` fields.

    ``decision`` must be one of: APPROVED | REJECTED | SKIPPED.
    - APPROVED — proceed to remediation with current root cause.
    - REJECTED — proceeds to remediation but incorporates feedback as a
                 top-priority recommendation note.
    - SKIPPED  — skips human review entirely (treated as APPROVED).
    """
    if req.decision not in ("APPROVED", "REJECTED", "SKIPPED"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="decision must be one of: APPROVED, REJECTED, SKIPPED",
        )

    try:
        await multi_agent_executor.submit_approval(
            investigation_id,
            {
                "decision":  req.decision,
                "feedback":  req.feedback,
                "reviewer":  req.reviewer,
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return {
        "investigation_id": investigation_id,
        "status":           "RUNNING",
        "message":          f"Approval ({req.decision}) submitted. Workflow resumed.",
    }


@router_v2.get("/{investigation_id}/result", summary="Get investigation result")
async def get_investigation_result(investigation_id: str) -> dict:
    """
    Return the completed investigation result including root cause analysis,
    recommendations, and RCA report metadata.
    """
    st = multi_agent_executor.get_status(investigation_id)
    if st.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    if st.get("status") != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Investigation is not yet complete (status={st.get('status')}).",
        )

    final = multi_agent_executor.get_result(investigation_id)
    if not final:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Result not found.")

    return _state_to_response(final)


@router_v2.get(
    "/{investigation_id}/report/markdown",
    summary="Download RCA report (Markdown)",
    response_class=PlainTextResponse,
)
async def get_report_markdown(investigation_id: str) -> PlainTextResponse:
    """Download the generated RCA report as GitHub-flavoured Markdown."""
    final = _require_completed_state(investigation_id)
    rca_report = final.get("rca_report") or {}

    # Try to regenerate markdown from the report builder
    md = rca_report.get("markdown")
    if not md:
        try:
            from app.agents.report.renderers.markdown import MarkdownRenderer
            from app.agents.report.builder import ReportBuilder
            report = ReportBuilder().build(final)
            md = MarkdownRenderer().render(report)
        except Exception as exc:
            logger.warning("Markdown report generation failed: %s", exc)
            md = _fallback_markdown(final)

    return PlainTextResponse(content=md, media_type="text/markdown")


@router_v2.get(
    "/{investigation_id}/report/pdf",
    summary="Download RCA report (PDF)",
)
async def get_report_pdf(investigation_id: str) -> Response:
    """Download the generated RCA report as a PDF."""
    final = _require_completed_state(investigation_id)

    try:
        from app.agents.report.renderers.pdf import PdfRenderer
        from app.agents.report.builder import ReportBuilder
        report = ReportBuilder().build(final)
        pdf_bytes = PdfRenderer().render(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="rca_{investigation_id}.pdf"'},
        )
    except Exception as exc:
        logger.exception("PDF generation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"PDF generation failed: {exc}",
        ) from exc


@router_v2.get("/{investigation_id}/agents", summary="Agents & notes for this investigation")
async def get_investigation_agents(investigation_id: str) -> dict:
    """
    Return the list of completed agents and all agent notes for this investigation.
    """
    st = multi_agent_executor.get_status(investigation_id)
    if st.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")

    final = multi_agent_executor.get_result(investigation_id) or {}
    return {
        "investigation_id":  investigation_id,
        "completed_agents":  final.get("completed_agents", []),
        "investigation_phase": final.get("investigation_phase"),
        "agent_notes":       final.get("agent_notes", []),
        "findings":          final.get("findings", []),
        "errors":            final.get("errors", []),
    }


@router_v2.get(
    "/memory/episodes",
    summary="List episodic memories per agent",
)
async def list_episodic_memories(
    agent: str = Query("", description="Filter by agent name (empty = all)"),
    limit: int = Query(10, ge=1, le=50),
) -> dict:
    """Return recent episodic memories stored by specialists."""
    agent_names = [
        "incident_commander", "log_investigator", "metrics_investigator",
        "database_investigator", "root_cause_specialist", "remediation_specialist",
    ]
    if agent:
        agent_names = [a for a in agent_names if a == agent]

    episodes: dict[str, list] = {}
    for name in agent_names:
        episodes[name] = agent_memory.recall_episodes(name, limit=limit)
    return {"episodes": episodes}


@router_v2.get(
    "/memory/investigations",
    summary="List investigation summaries",
)
async def list_investigation_summaries(
    limit: int = Query(20, ge=1, le=100),
) -> dict:
    """Return condensed summaries of completed investigations from memory."""
    summaries = agent_memory.list_investigation_summaries(limit=limit)
    return {"investigations": summaries, "count": len(summaries)}


@router_v2.delete(
    "/memory/episodes",
    summary="Clear episodic memory",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def clear_episodic_memory() -> None:
    """
    Wipes the in-process episodic memory store.
    Note: this only affects the current process lifetime.
    """
    from app.workflows.multi_agent.memory import _AgentMemory
    # Replace the store with a fresh one
    import app.workflows.multi_agent.memory as mem_module
    mem_module.agent_memory._store = mem_module.InMemoryStore()


@router_v2.post(
    "/stream",
    summary="SSE stream of investigation events",
)
async def stream_investigation(req: StartInvestigationRequest) -> StreamingResponse:
    """
    Start an investigation and stream events as Server-Sent Events.

    Event types:
    - agent_complete    — emitted after each specialist finishes
    - approval_required — workflow paused; submit POST /{id}/approve to resume
    - complete          — investigation finished
    - error             — investigation failed
    """
    payload = req.model_dump()

    async def _sse_generator():
        async for event in multi_agent_executor.stream_events(payload):
            data = json.dumps(event)
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router_v2.get("", summary="List all investigations")
async def list_investigations() -> dict:
    """Return a summary of all investigations known to this executor instance."""
    return {"investigations": multi_agent_executor.list_investigations()}


# ── internal helpers ──────────────────────────────────────────────────────────

def _require_completed_state(investigation_id: str) -> dict:
    st = multi_agent_executor.get_status(investigation_id)
    if st.get("status") == "NOT_FOUND":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
    if st.get("status") != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Investigation not yet complete (status={st.get('status')}).",
        )
    final = multi_agent_executor.get_result(investigation_id)
    if not final:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Result not found.")
    return final


def _state_to_response(state: dict) -> dict:
    """Convert a MultiAgentState dict into a clean API response payload."""
    rca   = state.get("root_cause_analysis") or {}
    rec   = state.get("recommendation_result") or {}
    report = state.get("rca_report") or {}

    return {
        "investigation_id":     state.get("investigation_id"),
        "investigation_phase":  state.get("investigation_phase"),
        "completed_agents":     state.get("completed_agents", []),
        "started_at":           state.get("started_at"),
        "completed_at":         state.get("completed_at"),

        # Incident
        "incident": {
            "title":       state.get("incident_title"),
            "description": state.get("incident_description"),
            "severity":    state.get("severity"),
            "service":     state.get("service_name"),
        },

        # Root cause
        "root_cause_analysis": {
            "root_cause":          rca.get("rootCause") or rca.get("root_cause"),
            "root_cause_type":     rca.get("rootCauseType") or rca.get("root_cause_type"),
            "confidence":          rca.get("confidence") or rca.get("confidence_score"),
            "contributing_factors": rca.get("contributing_factors", []),
            "alternative_hypotheses": rca.get("alternative_hypotheses", []),
            "recommended_immediate_action": rca.get("recommended_immediate_action"),
            "db_evidence":         rca.get("db_evidence"),
        },

        # Recommendations
        "recommendations": state.get("recommendations", []),

        # Report metadata
        "rca_report": {
            "report_id":       report.get("report_id"),
            "executive_summary": report.get("executive_summary"),
            "key_findings":    report.get("key_findings", []),
            "business_impact": report.get("business_impact"),
            "lessons_learned": report.get("lessons_learned", []),
            "has_pdf":         True,
            "has_markdown":    True,
        },

        # Human approval
        "human_approval": {
            "status":   state.get("human_approval_status"),
            "feedback": state.get("human_feedback"),
            "reviewer": state.get("human_reviewer"),
        },

        # Findings summary
        "findings_count": len(state.get("findings") or []),
        "errors_count":   len(state.get("errors") or []),

        # Agent communication
        "agent_notes_count": len(state.get("agent_notes") or []),
    }


def _fallback_markdown(state: dict) -> str:
    """Generate minimal Markdown if the full renderer is unavailable."""
    rca = state.get("root_cause_analysis") or {}
    lines = [
        f"# RCA Report — {state.get('incident_title', 'Incident')}",
        "",
        f"**Severity:** {state.get('severity', 'UNKNOWN')}  ",
        f"**Service:** {state.get('service_name', 'Unknown')}  ",
        "",
        "## Root Cause",
        "",
        (rca.get("rootCause") or rca.get("root_cause") or "_Undetermined_"),
        "",
        f"**Confidence:** {rca.get('confidence', 0):.0%}",
        "",
        "## Contributing Factors",
        "",
    ]
    for f in (rca.get("contributing_factors") or []):
        lines.append(f"- {f}")
    return "\n".join(lines)
