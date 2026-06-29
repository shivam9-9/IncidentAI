"""
Structured output types for the Metrics Analysis detection engine.

``MetricFinding``         — a single detected metric anomaly (CPU spike /
                           memory leak / error spike / throughput drop /
                           latency increase).
``MetricsAnalysisResult`` — the complete structured output, satisfying:
                               { findings: list, confidence: float, summary: str }
                           with rich per-category flags and backward-compat
                           scalar fields for downstream agents.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

FindingType = Literal[
    "cpu_spike",
    "memory_leak",
    "error_spike",
    "throughput_drop",
    "latency_increase",
    "correlation",       # cross-metric correlation finding
]

Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
Trend    = Literal["RISING", "FALLING", "STABLE", "OSCILLATING", "UNKNOWN"]


class MetricFinding(BaseModel):
    """A single detected signal in the metrics data."""

    # ── required ──────────────────────────────────────────────────────────────
    type:        FindingType
    severity:    Severity
    metric_name: str     # canonical name: CPU_USAGE | MEMORY_USAGE | RESPONSE_TIME | ERROR_RATE | THROUGHPUT
    summary:     str     # one-line human-readable description
    confidence:  float   # 0.0 – 1.0

    # ── metric values ──────────────────────────────────────────────────────────
    baseline_value: float | None = None   # normal / historical average
    current_value:  float | None = None   # observed anomalous value
    peak_value:     float | None = None   # worst observed value (max)
    change_pct:     float | None = None   # (current – baseline) / baseline × 100
    unit:           str   = ""            # %, ms, rps, …

    # ── temporal ──────────────────────────────────────────────────────────────
    trend:            Trend = "UNKNOWN"
    duration_estimate: str | None = None  # "~15 min", "ongoing"
    detected_at:       str | None = None  # ISO-8601 or relative ("T-22 min")

    # ── context ───────────────────────────────────────────────────────────────
    affected_services: list[str] = Field(default_factory=list)
    evidence:          list[dict[str, Any]] = Field(
        default_factory=list,
        description="Up to 3 raw metric data points or summary objects",
    )
    threshold_used:  float | None = None   # which threshold triggered this

    # ── correlation (for cross-metric findings only) ───────────────────────────
    correlated_metrics: list[str] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return max(0.0, min(1.0, v))

    @field_validator("evidence")
    @classmethod
    def cap_evidence(cls, v: list) -> list:
        return v[:3]

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class MetricsAnalysisResult(BaseModel):
    """
    Complete structured output of the Metrics Analysis engine.

    Primary contract::

        {
          "findings":   list[MetricFinding],
          "confidence": float,
          "summary":    str,
        }
    """

    # ── primary contract ──────────────────────────────────────────────────────
    findings:   list[MetricFinding]
    confidence: float
    summary:    str

    # ── per-category boolean flags ─────────────────────────────────────────────
    cpu_spike_detected:        bool = False
    memory_leak_detected:      bool = False
    error_spike_detected:      bool = False
    throughput_drop_detected:  bool = False
    latency_increase_detected: bool = False

    # ── scalar extraction (backward-compat; read by root_cause_analyzer) ───────
    cpu_spike:        float | None = None   # change_pct for CPU finding
    memory_spike:     float | None = None   # change_pct for memory finding
    error_rate_spike: float | None = None   # change_pct for error rate
    latency_spike:    float | None = None   # change_pct for latency
    throughput_drop:  float | None = None   # change_pct for throughput (negative)

    # ── aggregate context ─────────────────────────────────────────────────────
    incident_start_estimate: str | None = None
    affected_services:       list[str]  = Field(default_factory=list)
    total_metrics_analyzed:  int        = 0

    # ── backward-compat raw anomalies (read by report_generator) ─────────────
    anomalies: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return max(0.0, min(1.0, v))

    def to_state_dict(self) -> dict[str, Any]:
        """
        Serialise for storage in InvestigationState['metrics_analysis'].
        MetricFinding objects are stored as plain dicts.
        """
        d = self.model_dump(exclude_none=True)
        d["metric_findings"] = [f.to_dict() for f in self.findings]
        return d
