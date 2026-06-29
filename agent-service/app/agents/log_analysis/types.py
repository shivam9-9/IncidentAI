"""
Structured output types for the Log Analysis detection engine.

``LogFinding``       — a single detected signal (anomaly / spike / repeated error /
                       timeout pattern / database error).
``LogAnalysisResult``— the complete structured output of the engine, satisfying
                       the contract:
                           { findings: [], confidence: float, summary: str }
                       with additional diagnostic fields for downstream agents.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

FindingType = Literal[
    "anomaly",
    "spike",
    "repeated_error",
    "timeout",
    "database_error",
]

Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class LogFinding(BaseModel):
    """A single detected signal in the log data."""

    # ── required ──────────────────────────────────────────────────────────────
    type: FindingType
    severity: Severity
    pattern: str               # one-line human-readable description
    count: int                 # number of matching log lines
    confidence: float          # 0.0 – 1.0

    # ── evidence ──────────────────────────────────────────────────────────────
    evidence: list[str] = Field(
        default_factory=list,
        description="Up to 3 representative raw log lines",
    )
    affected_services: list[str] = Field(default_factory=list)

    # ── temporal ──────────────────────────────────────────────────────────────
    first_seen: str | None = Field(None, description="ISO-8601 timestamp of first occurrence")
    last_seen:  str | None = Field(None, description="ISO-8601 timestamp of last occurrence")

    # ── spike-specific (optional) ─────────────────────────────────────────────
    metric:         str | None   = Field(None, description="Metric name for spike findings")
    baseline_value: float | None = Field(None, description="Normal / baseline value")
    peak_value:     float | None = Field(None, description="Observed peak value")
    change_pct:     float | None = Field(None, description="Percentage change from baseline")

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return max(0.0, min(1.0, v))

    @field_validator("evidence")
    @classmethod
    def cap_evidence(cls, v: list[str]) -> list[str]:
        return v[:3]

    def to_dict(self) -> dict:
        return self.model_dump(exclude_none=True)


class LogAnalysisResult(BaseModel):
    """
    Complete structured output of the Log Analysis engine.

    Satisfies the required contract:
        { findings: list[LogFinding], confidence: float, summary: str }
    """

    # ── primary contract ──────────────────────────────────────────────────────
    findings:   list[LogFinding]
    confidence: float
    summary:    str

    # ── category counters (convenience) ──────────────────────────────────────
    anomaly_count:        int = 0
    spike_count:          int = 0
    repeated_error_count: int = 0
    timeout_count:        int = 0
    database_error_count: int = 0

    # ── aggregate statistics ──────────────────────────────────────────────────
    total_logs_analyzed: int = 0
    error_rate_pct:      float = 0.0
    warning_rate_pct:    float = 0.0

    unique_services:     list[str] = Field(default_factory=list)
    anomalous_services:  list[str] = Field(default_factory=list)

    # ── backward-compat fields (read by root_cause_analyzer) ──────────────────
    error_patterns: list[str] = Field(default_factory=list)
    top_errors:     list[str] = Field(default_factory=list)
    first_error_at: str | None = None
    last_error_at:  str | None = None

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return max(0.0, min(1.0, v))

    def to_state_dict(self) -> dict:
        """
        Serialise for storage in InvestigationState['log_analysis'].
        Keeps LogFinding objects as plain dicts (JSON-serialisable).
        """
        d = self.model_dump(exclude_none=True)
        d["log_findings"] = [f.to_dict() for f in self.findings]
        return d
