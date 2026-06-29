"""
Pydantic schemas for the Agent Service REST API.
These are the request/response contracts — separate from the internal
LangGraph TypedDicts in app/workflows/state.py.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ── requests ──────────────────────────────────────────────────────────────────

class InvestigationRequest(BaseModel):
    investigation_id:      str = Field(..., description="Unique investigation identifier")
    incident_id:           str = Field(..., description="Associated incident identifier")
    incident_title:        str = Field(default="Untitled Incident")
    incident_description:  str = Field(default="")
    severity:              str = Field(default="MEDIUM", description="CRITICAL | HIGH | MEDIUM | LOW")
    service_name:          str = Field(default="", description="Primary affected service (optional)")


# ── sub-response models ───────────────────────────────────────────────────────

class AgentFindingResponse(BaseModel):
    agent_name:       str
    finding:          str
    confidence_score: float
    reasoning:        str   = ""
    timestamp:        str   = ""
    duration_ms:      int   = 0


class AgentErrorResponse(BaseModel):
    agent_name: str
    error:      str
    timestamp:  str = ""


class RecommendationResponse(BaseModel):
    priority:         str
    title:            str
    description:      str
    action_items:     list[str] = Field(default_factory=list)
    estimated_effort: str = ""
    confidence:       float = 0.0


class RcaReportResponse(BaseModel):
    # ── identity ──────────────────────────────────────────────────────────────
    report_id:        str = ""
    investigation_id: str = ""
    incident_id:      str = ""
    generated_at:     str = ""

    # ── metadata ──────────────────────────────────────────────────────────────
    title:      str = ""
    severity:   str = ""
    scenario:   str = ""
    confidence: int = 0

    # ── sections ──────────────────────────────────────────────────────────────
    executive_summary:      str = ""
    timeline:               list[dict[str, Any]] = Field(default_factory=list)
    root_cause:             str = ""
    contributing_factors:   list[str] = Field(default_factory=list)
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    evidence:               list[dict[str, Any]] = Field(default_factory=list)
    impact:                 dict[str, Any] = Field(default_factory=dict)

    # ── recommendations ────────────────────────────────────────────────────────
    immediate_recommendations:  list[dict[str, Any]] = Field(default_factory=list)
    short_term_recommendations: list[dict[str, Any]] = Field(default_factory=list)
    long_term_recommendations:  list[dict[str, Any]] = Field(default_factory=list)
    prevention_measures:        list[str] = Field(default_factory=list)

    # ── backward-compat ────────────────────────────────────────────────────────
    recommendations_summary: str = ""


class RootCauseResponse(BaseModel):
    primary_cause:          str = ""
    contributing_factors:   list[str] = Field(default_factory=list)
    evidence_chain:         list[str] = Field(default_factory=list)
    confidence:             float = 0.0
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)


# ── top-level response ────────────────────────────────────────────────────────

class InvestigationResponse(BaseModel):
    investigation_id: str
    incident_id:      str = ""
    status:           str = "COMPLETED"

    # per-phase outputs
    incident_analysis:  dict[str, Any] = Field(default_factory=dict)
    log_analysis:       dict[str, Any] = Field(default_factory=dict)
    metrics_analysis:   dict[str, Any] = Field(default_factory=dict)
    root_cause_analysis: RootCauseResponse = Field(default_factory=RootCauseResponse)

    recommendations: list[RecommendationResponse] = Field(default_factory=list)
    rca_report:      RcaReportResponse             = Field(default_factory=RcaReportResponse)

    findings: list[AgentFindingResponse] = Field(default_factory=list)
    errors:   list[AgentErrorResponse]   = Field(default_factory=list)

    completed_agents: list[str] = Field(default_factory=list)
    started_at:       str | None = None
    completed_at:     str | None = None


# ── progress / status ─────────────────────────────────────────────────────────

class InvestigationStatusResponse(BaseModel):
    investigation_id:  str
    status:            str                # RUNNING | COMPLETED | FAILED | NOT_FOUND
    completed_agents:  list[str] = Field(default_factory=list)
    total_agents:      int = 6
    progress_pct:      float = 0.0
    errors:            list[dict[str, Any]] = Field(default_factory=list)
    completed_at:      str | None = None


# ── agent & workflow metadata ─────────────────────────────────────────────────

class AgentInfo(BaseModel):
    name:        str
    description: str


class WorkflowDefinition(BaseModel):
    name:  str
    nodes: list[str]
    edges: list[list[str]]
