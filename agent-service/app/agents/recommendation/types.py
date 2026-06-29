"""
Structured output types for the Recommendation generation engine.

``Recommendation``       — a single actionable recommendation with temporal
                           category (IMMEDIATE / SHORT_TERM / LONG_TERM),
                           priority, impact score, and evidence rationale.
``RecommendationResult`` — the complete engine output organised into three
                           temporal tiers plus a flat sorted list for backward
                           compatibility:
                             {
                               immediate:   list[Recommendation],
                               short_term:  list[Recommendation],
                               long_term:   list[Recommendation],
                               recommendations: list[Recommendation],  # flat sorted
                             }
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

RecommendationCategory = Literal["IMMEDIATE", "SHORT_TERM", "LONG_TERM"]
Priority = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
ImpactLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]

# Effort labels per category
EFFORT_LABELS: dict[str, str] = {
    "IMMEDIATE":  "< 30 minutes",
    "SHORT_TERM": "hours to 2 days",
    "LONG_TERM":  "days to weeks",
}

# Impact score weights (used for ranking within a tier)
_PRIORITY_WEIGHT: dict[str, float] = {"CRITICAL": 1.0, "HIGH": 0.80, "MEDIUM": 0.55, "LOW": 0.30}
_IMPACT_WEIGHT:   dict[str, float] = {"CRITICAL": 1.0, "HIGH": 0.85, "MEDIUM": 0.65, "LOW": 0.40}


class Recommendation(BaseModel):
    """
    A single actionable recommendation.
    """
    # ── identity ──────────────────────────────────────────────────────────────
    id:       str               # slug: "imm-001", "st-002", "lt-003"
    category: RecommendationCategory

    # ── classification ────────────────────────────────────────────────────────
    priority: Priority
    impact:   ImpactLevel       # business / user impact if NOT implemented

    # ── content ───────────────────────────────────────────────────────────────
    title:           str
    description:     str
    action_items:    list[str]
    estimated_effort: str       # human label, derived from category
    rationale:       str        # evidence-derived explanation

    # ── scoring ───────────────────────────────────────────────────────────────
    confidence:   float         # 0.0-1.0 confidence this will fix the problem
    impact_score: float         # 0.0-1.0 composite ranking score

    # ── metadata ──────────────────────────────────────────────────────────────
    tags: list[str] = Field(default_factory=list)

    @field_validator("confidence", "impact_score")
    @classmethod
    def clamp_float(cls, v: float) -> float:
        return round(max(0.0, min(1.0, v)), 3)

    @classmethod
    def compute_impact_score(
        cls,
        confidence: float,
        priority:   str,
        impact:     str,
    ) -> float:
        """Composite score for ranking within a tier (0.0 – 1.0)."""
        return round(
            confidence * 0.40
            + _PRIORITY_WEIGHT.get(priority, 0.55) * 0.35
            + _IMPACT_WEIGHT.get(impact, 0.65) * 0.25,
            3,
        )

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class RecommendationResult(BaseModel):
    """
    Complete structured output organised into three temporal tiers.

    Primary contract::

        {
          "immediate":   list[Recommendation],   # < 30 min – stop the bleeding
          "short_term":  list[Recommendation],   # hours-days – stabilise
          "long_term":   list[Recommendation],   # days-weeks – prevent recurrence
          "recommendations": list[Recommendation],  # flat, sorted by impact_score
        }
    """

    # ── primary contract ──────────────────────────────────────────────────────
    immediate:   list[Recommendation]
    short_term:  list[Recommendation]
    long_term:   list[Recommendation]

    # ── backward-compat flat list ─────────────────────────────────────────────
    recommendations: list[Recommendation] = Field(default_factory=list)

    # ── aggregate metadata ────────────────────────────────────────────────────
    summary:           str
    scenario:          str
    total_count:       int = 0
    immediate_count:   int = 0
    short_term_count:  int = 0
    long_term_count:   int = 0

    def to_state_dict(self) -> dict[str, Any]:
        """
        Serialise for storage in InvestigationState.

        Produces both the new 3-tier structure and the legacy flat
        ``recommendations`` list so downstream agents / the report generator
        keep working without modification.
        """
        def _ser(r: Recommendation) -> dict[str, Any]:
            d = r.to_dict()
            # keep legacy keys expected by existing tests
            d.setdefault("estimated_effort", r.estimated_effort)
            return d

        imm  = [_ser(r) for r in self.immediate]
        st   = [_ser(r) for r in self.short_term]
        lt   = [_ser(r) for r in self.long_term]
        flat = [_ser(r) for r in self.recommendations]

        return {
            # ── 3-tier primary output ─────────────────────────────────────────
            "immediate":         imm,
            "short_term":        st,
            "long_term":         lt,

            # ── flat list (backward-compat; read by report_generator) ─────────
            "recommendations":   flat,

            # ── summary metadata ──────────────────────────────────────────────
            "summary":           self.summary,
            "scenario":          self.scenario,
            "total_count":       self.total_count,
            "immediate_count":   self.immediate_count,
            "short_term_count":  self.short_term_count,
            "long_term_count":   self.long_term_count,
        }
