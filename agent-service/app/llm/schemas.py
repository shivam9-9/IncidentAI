"""
Per-agent Pydantic schemas for structured LLM output.

Each schema is passed to ``LangChainLLMClient.generate_structured()`` so that
the LLM is constrained to produce well-typed JSON via OpenAI function-calling
(or JSON-schema mode for other providers).

Fallback contract
-----------------
When the LLM is unavailable or returns bad output, ``generate_structured``
returns ``None``; every agent must handle this gracefully and fall back to
its deterministic engine output.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


# ── 1. Incident Analyzer ──────────────────────────────────────────────────────

class IncidentClassification(BaseModel):
    """
    Structured classification output for the Incident Analyzer agent.
    Replaces the keyword-lookup ``_SCENARIO_META`` table when a real LLM is
    available, giving richer contextual understanding.
    """
    incident_type: str = Field(
        description=(
            "Category slug: service_degradation | database_failure | "
            "resource_exhaustion | network_degradation | bad_deployment | "
            "authentication_failure | storage_exhaustion | "
            "business_critical_service_degradation"
        )
    )
    affected_components: list[str] = Field(
        description="List of system components likely impacted (e.g. payment-service, db-pool)."
    )
    severity_assessment: str = Field(
        description="One-sentence assessment of the severity and its operational implications."
    )
    root_cause_hypothesis: str = Field(
        description="Best initial hypothesis about the root cause, based on the incident description."
    )
    initial_timeline: str = Field(
        description="Estimated timeline description (e.g. 'Incident onset ~22 min ago')."
    )
    confidence: float = Field(
        description="Classification confidence between 0.0 and 1.0."
    )
    summary: str = Field(
        description="2–3 sentence executive-level summary of the incident."
    )

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp(cls, v: float) -> float:
        return max(0.0, min(1.0, float(v)))


# ── 2. Log Analyzer ───────────────────────────────────────────────────────────

class LogAnalysisEnrichment(BaseModel):
    """
    LLM-generated narrative enrichment for log analysis findings.
    The deterministic engine detects patterns; the LLM explains their significance.
    """
    error_narrative: str = Field(
        description=(
            "2–4 sentence narrative of the key log patterns observed and their "
            "operational significance."
        )
    )
    anomalous_services: list[str] = Field(
        description="Services exhibiting anomalous log patterns."
    )
    key_patterns: list[str] = Field(
        description="Top 3–5 distinct error/warning patterns with occurrence context."
    )
    business_impact: str = Field(
        description="One-sentence business impact statement derived from the log patterns."
    )
    root_cause_hint: str = Field(
        default="",
        description="A brief hypothesis about what the log patterns suggest as a root cause."
    )


# ── 3. Metrics Analyzer ───────────────────────────────────────────────────────

class MetricsAnalysisEnrichment(BaseModel):
    """
    LLM-generated narrative enrichment for metric anomaly findings.
    """
    performance_narrative: str = Field(
        description=(
            "2–4 sentence narrative of the performance anomalies: which metrics "
            "spiked, by how much, and in what order."
        )
    )
    bottleneck_assessment: str = Field(
        description="Identification of the primary bottleneck resource or operation."
    )
    correlation_insights: list[str] = Field(
        description=(
            "1–3 cross-metric correlations observed "
            "(e.g. 'CPU spike preceded latency increase by 2 min')."
        )
    )
    root_cause_hint: str = Field(
        default="",
        description="Hypothesis about the root cause implied by the metrics pattern."
    )


# ── 4. Root Cause Analyzer ────────────────────────────────────────────────────

class RootCauseLLMOutput(BaseModel):
    """
    Full root cause analysis from the LLM.  Used to *replace or enrich* the
    deterministic engine output when a real LLM is configured.
    The engine's evidence-weighting score is still used; the LLM refines the
    narrative and provides deeper contributing-factor analysis.
    """
    primary_cause: str = Field(
        description="Clear, specific statement of the primary root cause."
    )
    confidence: int = Field(
        description="Root cause confidence as an integer percentage 0–100."
    )
    evidence_narrative: str = Field(
        description=(
            "2–4 sentences describing the evidence chain that supports the "
            "identified root cause."
        )
    )
    contributing_factors: list[str] = Field(
        description=(
            "Ordered list of contributing factors (most important first). "
            "Each factor should be a complete sentence."
        )
    )
    alternative_hypotheses: list[dict[str, Any]] = Field(
        default_factory=list,
        description=(
            "Up to 3 alternative hypotheses. Each dict must have keys: "
            "'hypothesis' (str) and 'confidence' (int 0-100)."
        )
    )
    recommended_immediate_action: str = Field(
        description="The single most critical immediate action to take right now."
    )

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp(cls, v: int) -> int:
        return max(0, min(100, int(v)))


# ── 5. Recommendation Generator ───────────────────────────────────────────────

class RecommendationEnrichment(BaseModel):
    """
    LLM-generated contextual enrichment applied on top of the knowledge-base
    recommendation sets produced by ``RecommendationEngine``.
    """
    context_summary: str = Field(
        description=(
            "2–3 sentence summary of why these specific recommendations are "
            "most important for this incident."
        )
    )
    risk_assessment: str = Field(
        description="Risk of *not* implementing the recommended actions."
    )
    priority_reasoning: str = Field(
        description=(
            "Explanation of why the immediate actions must precede the "
            "short-term and long-term ones."
        )
    )
    additional_actions: list[str] = Field(
        default_factory=list,
        description=(
            "Up to 3 incident-specific additional actions not covered by the "
            "standard knowledge base."
        )
    )


# ── 6. Report Generator ───────────────────────────────────────────────────────

class ExecutiveSummaryOutput(BaseModel):
    """
    LLM-authored executive summary for the RCA report.
    This replaces the template-generated executive_summary in ``ReportBuilder``.
    """
    executive_summary: str = Field(
        description=(
            "3-paragraph executive summary suitable for a non-technical C-suite "
            "audience.  Paragraph 1: what happened and who was affected. "
            "Paragraph 2: root cause and evidence. "
            "Paragraph 3: remediation status and prevention."
        )
    )
    key_findings: list[str] = Field(
        description="Top 3–5 technical findings as concise bullet-point strings."
    )
    business_impact: str = Field(
        description="Quantified business impact statement (users affected, revenue at risk, SLA impact)."
    )
    lessons_learned: list[str] = Field(
        description="2–4 concise lessons learned / systemic improvements."
    )


# ── 7. Incident Commander — Investigation Plan ────────────────────────────────

class InvestigationPlan(BaseModel):
    """
    Structured investigation plan produced by the Incident Commander agent
    during the TRIAGE phase.  Determines which specialist investigators to
    dispatch and in which order.
    """
    incident_type: str = Field(
        description=(
            "Normalised incident category: service_degradation | database_failure | "
            "resource_exhaustion | network_degradation | bad_deployment | "
            "authentication_failure | storage_exhaustion | "
            "business_critical_service_degradation"
        )
    )
    severity_assessment: str = Field(
        description="Confirmed severity level: CRITICAL | HIGH | MEDIUM | LOW"
    )
    affected_services: list[str] = Field(
        description="Names of services or components affected by this incident."
    )
    investigators_needed: list[str] = Field(
        description=(
            "Ordered list of investigators to dispatch.  Must be a subset of: "
            "log_investigator, metrics_investigator, database_investigator.  "
            "Always include log_investigator and metrics_investigator.  "
            "Add database_investigator only if DB involvement is likely."
        )
    )
    db_investigation_likely: bool = Field(
        description=(
            "True if the incident description, title, or service name suggests "
            "database involvement (e.g. slow queries, connection failures)."
        )
    )
    commander_broadcast: str = Field(
        description=(
            "A concise broadcast message (≤ 80 words) to all investigators "
            "summarising the incident context and any known hypotheses they "
            "should prioritise."
        )
    )
    priority_hypothesis: str = Field(
        default="",
        description=(
            "Commander's leading hypothesis about the root cause before detailed "
            "investigation begins.  Investigators should validate or refute this."
        )
    )


# ── 8. Database Investigator ──────────────────────────────────────────────────

class DatabaseAnalysisOutput(BaseModel):
    """
    Structured output for the Database Investigator's LLM enrichment pass.
    Synthesises log and metric findings through a DB-lens to identify
    database-specific root cause contributors.
    """
    db_issue_type: str = Field(
        description=(
            "Primary DB issue category: slow_query | connection_pool_exhaustion | "
            "lock_contention | replication_lag | index_missing | "
            "disk_io_saturation | none"
        )
    )
    affected_tables: list[str] = Field(
        default_factory=list,
        description="Database tables or schemas identified as likely hotspots."
    )
    slow_query_indicators: list[str] = Field(
        default_factory=list,
        description=(
            "Evidence strings pointing to slow query execution "
            "(e.g. 'Query exceeded 5s threshold on payments table')."
        )
    )
    connection_pool_status: str = Field(
        default="unknown",
        description=(
            "Assessment of the DB connection pool: healthy | degraded | exhausted | unknown."
        )
    )
    root_cause_hypothesis: str = Field(
        description=(
            "DB specialist's hypothesis about which specific database issue is "
            "the primary or contributing root cause."
        )
    )
    confidence: float = Field(
        description="Confidence in the DB root cause hypothesis (0.0 – 1.0).",
    )
    summary: str = Field(
        description=(
            "2–3 sentence summary of database findings suitable for inclusion "
            "in the root cause brief."
        )
    )
    recommended_db_actions: list[str] = Field(
        default_factory=list,
        description=(
            "Up to 5 concrete, immediately actionable database remediation steps."
        )
    )

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp_confidence(cls, v: Any) -> float:
        try:
            f = float(v)
        except (TypeError, ValueError):
            return 0.5
        if f > 1.0:
            f /= 100.0
        return max(0.0, min(1.0, f))
