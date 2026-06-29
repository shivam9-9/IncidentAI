"""
Structured output types for the Root Cause Analysis engine.

``EvidenceItem``         — a single piece of correlated evidence (log finding,
                           metric finding, incident metadata, or cross-signal).
``RootCauseHypothesis``  — a ranked hypothesis with evidence chain and confidence.
``RootCauseResult``      — the complete engine output:
                             {
                               rootCause:        str,
                               confidence:       int (0-100),
                               evidence:         list[EvidenceItem],
                               affectedServices: list[str],
                             }
                           plus rich backward-compat fields for downstream agents.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

EvidenceSource = Literal["LOG", "METRICS", "INCIDENT", "CORRELATION"]
Severity       = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class EvidenceItem(BaseModel):
    """
    A single correlated evidence entry supporting (or refuting) a hypothesis.
    """
    source:   EvidenceSource          # where the signal came from
    type:     str                     # finding type: database_error, cpu_spike, …
    severity: Severity
    summary:  str                     # one-line human description
    weight:   float                   # contribution to confidence (0.0–0.40)
    detail:   dict[str, Any] = Field(default_factory=dict)   # raw values

    @field_validator("weight")
    @classmethod
    def clamp_weight(cls, v: float) -> float:
        return round(max(0.0, min(0.40, v)), 3)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class RootCauseHypothesis(BaseModel):
    """
    A single scored hypothesis produced by the engine.
    """
    id:                    str                   # slug: "database_connection_pool"
    root_cause:            str                   # human-readable cause statement
    confidence:            int                   # 0-100
    confidence_float:      float                 # 0.0-1.0
    evidence:              list[EvidenceItem]    # supporting evidence items
    contributing_factors:  list[str]
    affected_services:     list[str] = Field(default_factory=list)
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: int) -> int:
        return max(0, min(100, v))

    @field_validator("confidence_float")
    @classmethod
    def clamp_float(cls, v: float) -> float:
        return round(max(0.0, min(1.0, v)), 3)

    def to_dict(self) -> dict[str, Any]:
        d = self.model_dump(exclude_none=True)
        d["evidence"] = [e.to_dict() for e in self.evidence]
        return d


class RootCauseResult(BaseModel):
    """
    Complete output of the Root Cause Analysis engine.

    Primary contract (matches the user-facing API spec)::

        {
          "rootCause":        str,
          "confidence":       int,   # 0-100
          "evidence":         list[EvidenceItem],
          "affectedServices": list[str],
        }
    """

    # ── primary contract ─────────────────────────────────────────────────────
    root_cause:       str                 # top hypothesis cause statement
    confidence:       int                 # 0-100
    evidence:         list[EvidenceItem]  # correlated evidence chain
    affected_services: list[str]

    # ── enriched output ───────────────────────────────────────────────────────
    contributing_factors:   list[str]
    alternative_hypotheses: list[dict[str, Any]] = Field(default_factory=list)
    hypotheses:             list[RootCauseHypothesis] = Field(default_factory=list)
    scenario:               str = "service_degradation"

    # ── backward-compat (read by report_generator) ────────────────────────────
    primary_cause:    str = ""           # alias of root_cause
    confidence_float: float = 0.0       # 0.0-1.0 version of confidence
    evidence_chain:   list[str] = Field(default_factory=list)  # text summaries

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: int) -> int:
        return max(0, min(100, v))

    def to_state_dict(self) -> dict[str, Any]:
        """
        Serialise for storage in InvestigationState['root_cause_analysis'].

        Keys follow the user-facing spec (camelCase aliases provided as
        additional top-level keys for API serialisation convenience).
        """
        return {
            # ── primary spec (camelCase) ──────────────────────────────────────
            "rootCause":        self.root_cause,
            "confidence":       self.confidence,
            "evidence":         [e.to_dict() for e in self.evidence],
            "affectedServices": self.affected_services,

            # ── snake_case duplicates (consumed by downstream agents) ─────────
            "root_cause":            self.root_cause,
            "confidence_score":      self.confidence,
            "confidence_float":      self.confidence_float,
            "evidence_items":        [e.to_dict() for e in self.evidence],
            "affected_services":     self.affected_services,
            "contributing_factors":  self.contributing_factors,
            "alternative_hypotheses": self.alternative_hypotheses,
            "hypotheses":            [h.to_dict() for h in self.hypotheses],
            "scenario":              self.scenario,

            # ── backward-compat ───────────────────────────────────────────────
            "primary_cause":   self.primary_cause or self.root_cause,
            "evidence_chain":  self.evidence_chain,
        }
