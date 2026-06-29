"""
Structured output types for the RCA Report generation pipeline.

RcaReport
─────────
The canonical report object, containing all six sections:
  executive_summary · timeline · root_cause · evidence · impact · recommendations

Two export formats are supported:
  ``to_markdown()``   — GitHub-flavoured Markdown string.
  ``to_pdf_bytes()``  — PDF binary (reportlab).

The ``to_state_dict()`` serialisation is stored in state["rca_report"] for
the API layer and the investigation executor.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


# ── sub-models ────────────────────────────────────────────────────────────────

class TimelineEvent(BaseModel):
    """A single timestamped entry in the incident timeline."""
    timestamp:   str
    event:       str
    source:      Literal["LOG", "METRICS", "INCIDENT", "DETECTION", "RESOLUTION", "SYSTEM"]
    severity:    Literal["INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    relative_ts: str = ""   # e.g. "T-22 min" (computed by builder)


class EvidenceEntry(BaseModel):
    """A single piece of correlated evidence included in the report."""
    source:   str
    type:     str
    severity: str
    summary:  str
    weight:   float = 0.0
    detail:   dict[str, Any] = Field(default_factory=dict)


class ImpactSummary(BaseModel):
    """Quantitative and qualitative impact assessment."""
    affected_services:      list[str]
    error_rate_change_pct:  float | None = None
    latency_change_pct:     float | None = None
    throughput_change_pct:  float | None = None
    cpu_change_pct:         float | None = None
    memory_change_pct:      float | None = None
    estimated_duration:     str = "Until resolution"
    severity:               str = "HIGH"
    user_facing:            bool = True
    estimated_users_affected: str = "Unknown"


class RecommendationEntry(BaseModel):
    """A single recommendation entry for the report."""
    category:         str   # IMMEDIATE | SHORT_TERM | LONG_TERM
    priority:         str
    title:            str
    description:      str
    action_items:     list[str]
    estimated_effort: str
    confidence:       float
    impact_score:     float = 0.0


# ── primary report model ──────────────────────────────────────────────────────

class RcaReport(BaseModel):
    """
    Complete Root Cause Analysis report.

    Sections
    --------
    executive_summary       — high-level narrative (non-technical audience)
    timeline                — ordered list of incident events
    root_cause              — winning hypothesis + confidence
    contributing_factors    — ordered list of root-cause drivers
    evidence                — correlated signals (log + metric + correlation)
    impact                  — quantitative and qualitative impact
    recommendations         — 3-tier action plan
    prevention_measures     — follow-up actions

    Exports
    -------
    to_markdown()           → GitHub-flavoured Markdown string
    to_pdf_bytes()          → PDF binary (reportlab)
    to_state_dict()         → dict for InvestigationState["rca_report"]
    """

    # ── identity ──────────────────────────────────────────────────────────────
    report_id:         str = Field(default_factory=lambda: f"rca-{uuid.uuid4().hex[:8]}")
    investigation_id:  str = ""
    incident_id:       str = ""
    generated_at:      str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # ── metadata ──────────────────────────────────────────────────────────────
    title:    str
    severity: str
    scenario: str = "service_degradation"
    confidence: int = 0   # root-cause confidence 0-100

    # ── sections ──────────────────────────────────────────────────────────────
    executive_summary:      str
    timeline:               list[TimelineEvent] = Field(default_factory=list)
    root_cause:             str
    contributing_factors:   list[str] = Field(default_factory=list)
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    evidence:               list[EvidenceEntry] = Field(default_factory=list)
    impact:                 ImpactSummary
    immediate_recs:         list[RecommendationEntry] = Field(default_factory=list)
    short_term_recs:        list[RecommendationEntry] = Field(default_factory=list)
    long_term_recs:         list[RecommendationEntry] = Field(default_factory=list)
    prevention_measures:    list[str] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: int) -> int:
        return max(0, min(100, v))

    # ── exports ───────────────────────────────────────────────────────────────

    def to_markdown(self) -> str:
        from app.agents.report.renderers.markdown import MarkdownRenderer
        return MarkdownRenderer().render(self)

    def to_pdf_bytes(self) -> bytes:
        from app.agents.report.renderers.pdf import PdfRenderer
        return PdfRenderer().render(self)

    def to_state_dict(self) -> dict[str, Any]:
        """
        Serialise for storage in ``InvestigationState["rca_report"]``.
        Markdown and PDF are generated on demand (not stored in state).
        """
        all_recs = [
            *[r.model_dump() for r in self.immediate_recs],
            *[r.model_dump() for r in self.short_term_recs],
            *[r.model_dump() for r in self.long_term_recs],
        ]
        return {
            # ── identity ──────────────────────────────────────────────────────
            "report_id":        self.report_id,
            "investigation_id": self.investigation_id,
            "incident_id":      self.incident_id,
            "generated_at":     self.generated_at,

            # ── metadata ──────────────────────────────────────────────────────
            "title":      self.title,
            "severity":   self.severity,
            "scenario":   self.scenario,
            "confidence": self.confidence,

            # ── sections ──────────────────────────────────────────────────────
            "executive_summary":      self.executive_summary,
            "timeline":               [t.model_dump() for t in self.timeline],
            "root_cause":             self.root_cause,
            "contributing_factors":   self.contributing_factors,
            "alternative_hypotheses": self.alternative_hypotheses,
            "evidence":               [e.model_dump() for e in self.evidence],
            "impact":                 self.impact.model_dump(exclude_none=True),
            "immediate_recommendations":  [r.model_dump() for r in self.immediate_recs],
            "short_term_recommendations": [r.model_dump() for r in self.short_term_recs],
            "long_term_recommendations":  [r.model_dump() for r in self.long_term_recs],
            "recommendations":        all_recs,
            "prevention_measures":    self.prevention_measures,

            # ── backward-compat fields ─────────────────────────────────────────
            "primary_cause":  self.root_cause,
            "recommendations_summary": self._rec_summary(),
        }

    def _rec_summary(self) -> str:
        lines: list[str] = []
        for rec in [*self.immediate_recs, *self.short_term_recs, *self.long_term_recs][:5]:
            lines.append(f"[{rec.priority}] {rec.title} (effort: {rec.estimated_effort})")
        return "\n".join(lines) or "No recommendations generated."
