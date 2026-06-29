"""
InvestigationState — the single source of truth passed through every node
of the LangGraph investigation workflow.

Design rules
------------
* Use TypedDict with total=False so individual agents can return partial
  state dicts — LangGraph merges them with the current state.
* For fields that accumulate across sequential nodes (findings, errors)
  use Annotated[list, operator.add] as the reducer.
* Nested structured-output dicts are defined as plain TypedDicts for
  IDE support; they are not persisted separately.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any
from typing_extensions import TypedDict

from langgraph.graph.message import add_messages


# ── per-agent finding (accumulated via operator.add) ──────────────────────────

class AgentFinding(TypedDict, total=False):
    agent_name: str
    finding: str           # one-sentence human-readable finding
    confidence_score: float
    reasoning: str         # chain-of-thought explanation
    timestamp: str         # ISO-8601
    duration_ms: int


class AgentError(TypedDict, total=False):
    agent_name: str
    error: str
    timestamp: str


# ── structured per-phase output dicts ────────────────────────────────────────

class IncidentAnalysisOutput(TypedDict, total=False):
    summary: str
    incident_type: str          # service_degradation | outage | db_issue | …
    affected_components: list[str]
    severity_assessment: str
    initial_timeline: str
    confidence: float
    duration_ms: int


class LogAnalysisOutput(TypedDict, total=False):
    # ── primary contract (from LogAnalysisResult) ─────────────────────────────
    findings:    list[dict[str, Any]]   # serialised LogFinding objects
    confidence:  float
    summary:     str

    # ── same list as findings (stored under both keys for convenience) ────────
    log_findings: list[dict[str, Any]]

    # ── per-category counts ───────────────────────────────────────────────────
    anomaly_count:        int
    spike_count:          int
    repeated_error_count: int
    timeout_count:        int
    database_error_count: int

    # ── aggregate stats ───────────────────────────────────────────────────────
    total_logs_analyzed: int
    error_rate_pct:      float
    warning_rate_pct:    float
    unique_services:     list[str]
    anomalous_services:  list[str]

    # ── backward-compat (read by root_cause_analyzer / metrics_analyzer) ──────
    error_patterns: list[str]
    top_errors:     list[str]
    first_error_at: str | None
    last_error_at:  str | None
    duration_ms:    int


class MetricsAnalysisOutput(TypedDict, total=False):
    # ── primary contract (from MetricsAnalysisResult) ─────────────────────────
    findings:   list[dict[str, Any]]   # serialised MetricFinding objects
    confidence: float
    summary:    str

    # ── same list stored under metric_findings for convenience ────────────────
    metric_findings: list[dict[str, Any]]

    # ── per-category boolean flags ─────────────────────────────────────────────
    cpu_spike_detected:        bool
    memory_leak_detected:      bool
    error_spike_detected:      bool
    throughput_drop_detected:  bool
    latency_increase_detected: bool

    # ── scalar extractions (backward-compat; read by root_cause_analyzer) ─────
    cpu_spike:        float | None
    memory_spike:     float | None
    error_rate_spike: float | None
    latency_spike:    float | None
    throughput_drop:  float | None

    # ── aggregate context ──────────────────────────────────────────────────────
    incident_start_estimate: str | None
    affected_services:       list[str]
    total_metrics_analyzed:  int

    # ── backward-compat (read by report_generator / root_cause_analyzer) ──────
    anomalies:  list[dict[str, Any]]   # [{metric, baseline, current, change_pct}]
    duration_ms: int


class RootCauseOutput(TypedDict, total=False):
    # ── primary contract (user-facing API spec — camelCase) ───────────────────
    rootCause:        str            # top-ranked root cause statement
    confidence:       int            # 0-100
    evidence:         list[dict[str, Any]]  # list of EvidenceItem dicts
    affectedServices: list[str]

    # ── snake_case duplicates (consumed by downstream agents) ─────────────────
    root_cause:            str
    confidence_score:      int       # 0-100
    confidence_float:      float     # 0.0-1.0
    evidence_items:        list[dict[str, Any]]
    affected_services:     list[str]
    contributing_factors:  list[str]
    alternative_hypotheses: list[dict[str, Any]]
    hypotheses:            list[dict[str, Any]]  # all ranked hypothesis dicts
    scenario:              str                   # winning hypothesis id

    # ── backward-compat (read by report_generator) ────────────────────────────
    primary_cause:  str              # alias of root_cause
    evidence_chain: list[str]        # text summaries of evidence items
    duration_ms:    int


class RecommendationItem(TypedDict, total=False):
    # ── legacy flat item (backward-compat) ────────────────────────────────────
    priority:         str    # CRITICAL | HIGH | MEDIUM | LOW
    title:            str
    description:      str
    action_items:     list[str]
    estimated_effort: str    # "< 30 minutes" | "hours to 2 days" | "days to weeks"
    confidence:       float

    # ── enriched fields (from RecommendationEngine) ───────────────────────────
    id:           str    # "imm-001", "st-002", "lt-003"
    category:     str    # IMMEDIATE | SHORT_TERM | LONG_TERM
    impact:       str    # CRITICAL | HIGH | MEDIUM | LOW
    impact_score: float  # 0.0-1.0 ranking score
    rationale:    str    # evidence-derived explanation
    tags:         list[str]


class RecommendationResultOutput(TypedDict, total=False):
    """3-tier structured output from the Recommendation Engine."""

    # ── primary 3-tier contract ───────────────────────────────────────────────
    immediate:  list[dict[str, Any]]   # list of serialised Recommendation dicts
    short_term: list[dict[str, Any]]
    long_term:  list[dict[str, Any]]

    # ── flat sorted list (backward-compat; read by report_generator) ──────────
    recommendations: list[dict[str, Any]]

    # ── aggregate metadata ────────────────────────────────────────────────────
    summary:          str
    scenario:         str
    total_count:      int
    immediate_count:  int
    short_term_count: int
    long_term_count:  int


class RcaReportOutput(TypedDict, total=False):
    # ── identity ──────────────────────────────────────────────────────────────
    report_id:        str
    investigation_id: str
    incident_id:      str
    generated_at:     str           # ISO-8601

    # ── metadata ──────────────────────────────────────────────────────────────
    title:      str
    severity:   str
    scenario:   str
    confidence: int                 # root-cause confidence 0-100

    # ── sections ──────────────────────────────────────────────────────────────
    executive_summary:      str
    timeline:               list[dict[str, Any]]   # serialised TimelineEvent objects
    root_cause:             str
    contributing_factors:   list[str]
    alternative_hypotheses: list[dict[str, Any]]
    evidence:               list[dict[str, Any]]   # serialised EvidenceEntry objects
    impact:                 dict[str, Any]          # serialised ImpactSummary

    # ── recommendations (3-tier) ───────────────────────────────────────────────
    immediate_recommendations:  list[dict[str, Any]]
    short_term_recommendations: list[dict[str, Any]]
    long_term_recommendations:  list[dict[str, Any]]
    recommendations:            list[dict[str, Any]]  # flat, sorted (backward-compat)
    prevention_measures:        list[str]

    # ── backward-compat aliases (consumed by older routes) ────────────────────
    primary_cause:           str
    recommendations_summary: str


# ── top-level graph state ─────────────────────────────────────────────────────

class InvestigationState(TypedDict, total=False):
    """
    Shared state passed through every node of the investigation workflow.

    Field naming conventions
    ------------------------
    * ``*_data``   : raw payload fetched from the backend API
    * ``*_analysis``: structured output produced by an analyzer agent
    * ``findings``  : accumulated via ``operator.add`` (each agent appends)
    * ``errors``    : accumulated via ``operator.add`` (never raise inside nodes)
    """

    # ── input ────────────────────────────────────────────────────────────────
    investigation_id: str
    incident_id: str
    incident_title: str
    incident_description: str
    severity: str        # CRITICAL | HIGH | MEDIUM | LOW
    service_name: str    # primary affected service (may be inferred)

    # ── evidence (populated by early agents via HTTP tools) ───────────────────
    incident_data: dict[str, Any]        # raw incident JSON from backend
    raw_logs: list[dict[str, Any]]       # up to 500 most recent log entries
    raw_metrics: list[dict[str, Any]]    # metric summary objects from backend

    # ── per-phase structured outputs ──────────────────────────────────────────
    incident_analysis: IncidentAnalysisOutput
    log_analysis: LogAnalysisOutput
    metrics_analysis: MetricsAnalysisOutput
    root_cause_analysis: RootCauseOutput

    # ── final outputs ─────────────────────────────────────────────────────────
    recommendation_result: RecommendationResultOutput   # 3-tier structured output
    recommendations: list[RecommendationItem]           # flat list (backward-compat)
    rca_report: RcaReportOutput

    # ── tracking (accumulated across all nodes) ───────────────────────────────
    findings: Annotated[list[AgentFinding], operator.add]
    errors:   Annotated[list[AgentError],   operator.add]

    current_agent:    str
    completed_agents: list[str]
    started_at:       str   # ISO-8601
    completed_at:     str   # ISO-8601 (set by report generator)

    # ── LangGraph message history ─────────────────────────────────────────────
    messages: Annotated[list, add_messages]
