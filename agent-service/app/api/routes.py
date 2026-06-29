"""
Agent Service API Routes
────────────────────────
Endpoints:

  POST  /investigations/execute              — synchronous (awaits full result)
  POST  /investigations/stream               — SSE streaming (per-agent events)
  GET   /investigations/{id}/status          — poll execution progress
  GET   /investigations/{id}/report/markdown — download report as Markdown
  GET   /investigations/{id}/report/pdf      — download report as PDF
  GET   /agents                              — list registered agents
  GET   /workflows/investigation             — workflow graph definition
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse, Response, StreamingResponse

from app.agents.registry import agent_registry
from app.agents.report.builder import ReportBuilder
from app.models.schemas import (
    AgentErrorResponse,
    AgentFindingResponse,
    AgentInfo,
    InvestigationRequest,
    InvestigationResponse,
    InvestigationStatusResponse,
    RcaReportResponse,
    RecommendationResponse,
    RootCauseResponse,
    WorkflowDefinition,
)
from app.services.investigation_executor import investigation_executor
from app.workflows.state import InvestigationState

logger = logging.getLogger(__name__)
router = APIRouter()

_report_builder = ReportBuilder()


# ── helpers ────────────────────────────────────────────────────────────────────

def _state_to_response(state: InvestigationState, inv_id: str) -> InvestigationResponse:
    """Map a completed InvestigationState to the API response model."""
    rca_raw  = state.get("rca_report") or {}
    rc_raw   = state.get("root_cause_analysis") or {}
    recs_raw = state.get("recommendations") or []

    return InvestigationResponse(
        investigation_id  = inv_id,
        incident_id       = state.get("incident_id", ""),
        status            = "FAILED" if state.get("errors") else "COMPLETED",
        incident_analysis = state.get("incident_analysis") or {},
        log_analysis      = state.get("log_analysis")      or {},
        metrics_analysis  = state.get("metrics_analysis")  or {},
        root_cause_analysis = RootCauseResponse(
            primary_cause          = rc_raw.get("primary_cause", ""),
            contributing_factors   = rc_raw.get("contributing_factors", []),
            evidence_chain         = rc_raw.get("evidence_chain", []),
            confidence             = float(rc_raw.get("confidence", 0.0)),
            alternative_hypotheses = rc_raw.get("alternative_hypotheses", []),
        ),
        recommendations = [
            RecommendationResponse(
                priority         = r.get("priority", "LOW"),
                title            = r.get("title", ""),
                description      = r.get("description", ""),
                action_items     = r.get("action_items", []),
                estimated_effort = r.get("estimated_effort", ""),
                confidence       = float(r.get("confidence", 0.0)),
            )
            for r in recs_raw
        ],
        rca_report = RcaReportResponse(
            report_id                   = rca_raw.get("report_id", ""),
            investigation_id            = rca_raw.get("investigation_id", ""),
            incident_id                 = rca_raw.get("incident_id", ""),
            generated_at                = rca_raw.get("generated_at", ""),
            title                       = rca_raw.get("title", ""),
            severity                    = rca_raw.get("severity", ""),
            scenario                    = rca_raw.get("scenario", ""),
            confidence                  = int(rca_raw.get("confidence", 0)),
            executive_summary           = rca_raw.get("executive_summary", ""),
            timeline                    = rca_raw.get("timeline", []),
            root_cause                  = rca_raw.get("root_cause", ""),
            contributing_factors        = rca_raw.get("contributing_factors", []),
            alternative_hypotheses      = rca_raw.get("alternative_hypotheses", []),
            evidence                    = rca_raw.get("evidence", []),
            impact                      = rca_raw.get("impact", {}),
            immediate_recommendations   = rca_raw.get("immediate_recommendations", []),
            short_term_recommendations  = rca_raw.get("short_term_recommendations", []),
            long_term_recommendations   = rca_raw.get("long_term_recommendations", []),
            prevention_measures         = rca_raw.get("prevention_measures", []),
            recommendations_summary     = rca_raw.get("recommendations_summary", ""),
        ),
        findings = [
            AgentFindingResponse(
                agent_name       = f.get("agent_name", ""),
                finding          = f.get("finding", ""),
                confidence_score = float(f.get("confidence_score", 0.0)),
                reasoning        = f.get("reasoning", ""),
                timestamp        = f.get("timestamp", ""),
                duration_ms      = int(f.get("duration_ms", 0)),
            )
            for f in (state.get("findings") or [])
        ],
        errors = [
            AgentErrorResponse(
                agent_name = e.get("agent_name", ""),
                error      = e.get("error", ""),
                timestamp  = e.get("timestamp", ""),
            )
            for e in (state.get("errors") or [])
        ],
        completed_agents = state.get("completed_agents") or [],
        started_at       = state.get("started_at"),
        completed_at     = state.get("completed_at"),
    )


# ── endpoints ─────────────────────────────────────────────────────────────────

@router.post("/investigations/execute", response_model=InvestigationResponse)
async def execute_investigation(request: InvestigationRequest) -> InvestigationResponse:
    """
    Run the full investigation pipeline synchronously.
    Awaits completion of all 6 agent nodes before returning.
    Typical duration: 1–5 seconds with mock LLM.
    """
    try:
        state = await investigation_executor.async_execute(request.model_dump())
    except Exception as exc:
        logger.exception("Investigation execution failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return _state_to_response(state, request.investigation_id)


@router.post("/investigations/stream")
async def stream_investigation(request: InvestigationRequest) -> StreamingResponse:
    """
    Run the investigation pipeline and stream per-agent progress events
    as Server-Sent Events.

    Client receives events:
      - ``workflow_start``
      - ``agent_start``   (one per agent, before it runs)
      - ``agent_complete``(one per agent, after it finishes; includes finding)
      - ``workflow_complete`` (includes full result payload)
      - ``error``         (if workflow fails)

    Connect with:
      ``EventSource('/api/v1/investigations/stream')``
    or ``fetch(url, { method: 'POST', body: JSON.stringify(request) })``
    then read the readable stream.
    """
    return StreamingResponse(
        investigation_executor.stream_events(request.model_dump()),
        media_type="text/event-stream",
        headers={
            "Cache-Control":     "no-cache",
            "X-Accel-Buffering": "no",   # disable nginx buffering
        },
    )


@router.get("/investigations/{investigation_id}/status", response_model=InvestigationStatusResponse)
async def get_investigation_status(investigation_id: str) -> InvestigationStatusResponse:
    """Poll the progress of a running or completed investigation."""
    progress = investigation_executor.get_progress(investigation_id)
    if progress is None:
        return InvestigationStatusResponse(
            investigation_id = investigation_id,
            status           = "NOT_FOUND",
        )

    completed = progress.get("completed_agents", [])
    total     = 6
    return InvestigationStatusResponse(
        investigation_id = investigation_id,
        status           = progress.get("status", "UNKNOWN"),
        completed_agents = completed,
        total_agents     = total,
        progress_pct     = round(len(completed) / total * 100, 1),
        errors           = progress.get("errors", []),
        completed_at     = progress.get("completed_at"),
    )


@router.get("/investigations/{investigation_id}/report/markdown")
async def export_report_markdown(investigation_id: str) -> PlainTextResponse:
    """
    Export the completed investigation report as GitHub-Flavoured Markdown.

    Returns ``text/markdown`` with a ``Content-Disposition`` header so
    browsers will prompt a download named ``rca-{investigation_id}.md``.

    404 if the investigation is not found or has not yet completed.
    """
    state = investigation_executor.get_state(investigation_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found")

    rca_raw = state.get("rca_report")
    if not rca_raw:
        raise HTTPException(
            status_code=404,
            detail="Report not yet generated — investigation may still be running",
        )

    try:
        report   = _report_builder.build(dict(state))
        markdown = report.to_markdown()
    except Exception as exc:
        logger.exception("Markdown export failed for %s", investigation_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    filename = f"rca-{investigation_id}.md"
    return PlainTextResponse(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/investigations/{investigation_id}/report/pdf")
async def export_report_pdf(investigation_id: str) -> Response:
    """
    Export the completed investigation report as a professional PDF.

    Returns ``application/pdf`` with a ``Content-Disposition`` header so
    browsers will prompt a download named ``rca-{investigation_id}.pdf``.

    Falls back to a 503 with descriptive message if reportlab is not
    installed (should not happen in production).

    404 if the investigation is not found or has not yet completed.
    """
    state = investigation_executor.get_state(investigation_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found")

    rca_raw = state.get("rca_report")
    if not rca_raw:
        raise HTTPException(
            status_code=404,
            detail="Report not yet generated — investigation may still be running",
        )

    try:
        report    = _report_builder.build(dict(state))
        pdf_bytes = report.to_pdf_bytes()
    except Exception as exc:
        logger.exception("PDF export failed for %s", investigation_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not pdf_bytes:
        raise HTTPException(
            status_code=503,
            detail="PDF generation unavailable: reportlab is not installed",
        )

    filename = f"rca-{investigation_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/agents", response_model=list[AgentInfo])
async def list_agents() -> list[AgentInfo]:
    """Return metadata for all registered agents in pipeline order."""
    return [AgentInfo(**a) for a in agent_registry.list_agents()]


@router.get("/workflows/investigation", response_model=WorkflowDefinition)
async def get_workflow_definition() -> WorkflowDefinition:
    """Return the graph topology (nodes + edges) for the investigation pipeline."""
    return WorkflowDefinition(**investigation_executor.get_workflow_definition())


@router.get("/llm/usage")
async def get_llm_token_usage() -> dict:
    """
    Return aggregate LLM token usage statistics across all investigations.

    Response shape::

        {
          "totals": {
            "prompt_tokens":     int,
            "completion_tokens": int,
            "total_tokens":      int,
            "total_calls":       int,
            "failed_calls":      int,
            "success_rate":      float,
          },
          "by_model": { "<model>": {"prompt_tokens": int, ...} },
          "by_agent": { "<agent>": {"total_tokens": int, ...} },
          "recent_calls": [ {...} ]    // last 100 calls
        }

    Reset by calling ``DELETE /llm/usage``.
    """
    from app.llm.token_tracker import token_tracker
    return token_tracker.get_stats()


@router.delete("/llm/usage", status_code=204)
async def reset_llm_token_usage() -> None:
    """Reset the in-memory token usage counters."""
    from app.llm.token_tracker import token_tracker
    token_tracker.reset()
