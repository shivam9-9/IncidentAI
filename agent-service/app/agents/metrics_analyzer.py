"""
Metrics Analyzer Agent
──────────────────────
Node 3 of 6.  Fetches metric summaries from the backend and runs the full
Metrics Analysis Engine against them.

Responsibilities
----------------
• Fetch MetricSummary objects for the affected service (CPU, Memory, Response
  Time, Error Rate, Throughput) via the backend API.
• Run all five detectors via ``MetricsAnalysisEngine.analyze()``:
    – CPU spike detection        (threshold + rapid-rise detection)
    – Memory leak detection      (high utilisation + leak pattern)
    – Error spike detection      (absolute rate + relative doubling)
    – Throughput drop detection  (drop from baseline + near-zero)
    – Latency increase detection (relative change + SLO breach)
• Cross-correlate signals to identify saturation / GC-pressure / cascade patterns.
• Fall back to ``mock_analysis()`` when no real metrics are available.

Structured output
-----------------
``state["metrics_analysis"]`` is set to ``MetricsAnalysisResult.to_state_dict()``:
    {
        "findings":                  [<MetricFinding dicts>],   # ← primary contract
        "confidence":                float,
        "summary":                   str,
        "metric_findings":           [<same as findings>],
        "cpu_spike_detected":        bool,
        "memory_leak_detected":      bool,
        "error_spike_detected":      bool,
        "throughput_drop_detected":  bool,
        "latency_increase_detected": bool,
        "cpu_spike":                 float | None,
        "memory_spike":              float | None,
        "latency_spike":             float | None,
        "error_rate_spike":          float | None,
        "throughput_drop":           float | None,
        "anomalies":                 [<backward-compat dicts>],
        ...
    }

Consumes: ``service_name``, ``incident_analysis``, ``log_analysis``
Produces: ``metrics_analysis``, ``raw_metrics``
"""

from __future__ import annotations

from typing import Any

from app.agents.base import BaseAgent
from app.agents.metrics_analysis.engine import MetricsAnalysisEngine
from app.llm.schemas import MetricsAnalysisEnrichment
from app.tools.base import TOOL_REGISTRY
from app.workflows.state import InvestigationState

_engine = MetricsAnalysisEngine()


class MetricsAnalyzerAgent(BaseAgent):
    name        = "metrics_analyzer"
    description = (
        "Fetches metric summaries and runs 5 detectors: CPU spikes, memory leaks, "
        "error spikes, throughput drops, latency increases"
    )

    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        service_name     = state.get("service_name", "")
        incident_title   = state.get("incident_title", "")
        incident_desc    = state.get("incident_description", "")
        severity         = state.get("severity", "MEDIUM")
        log_analysis     = state.get("log_analysis") or {}
        incident_analysis = state.get("incident_analysis") or {}

        # ── 1. Fetch metric summaries from backend ────────────────────────────
        tool        = TOOL_REGISTRY["fetch_metric_summary"]
        tool_result = tool.execute(service_name=service_name)

        raw_metrics: list[dict[str, Any]] = []

        if tool_result.success:
            data = tool_result.data or []
            raw_metrics = data if isinstance(data, list) else [data]

        # ── 2. Run detection engine ───────────────────────────────────────────
        incident_ctx: dict[str, Any] = {
            "service_name":   service_name,
            "incident_title": incident_title,
            "first_error_at": log_analysis.get("first_error_at"),
            **incident_analysis,
        }

        if raw_metrics:
            result = _engine.analyze(raw_metrics, incident_ctx)
        else:
            scenario = self._detect_scenario(incident_title, incident_desc)
            result   = _engine.mock_analysis(scenario, incident_ctx)

        # ── 3. Merge affected services from log analysis ───────────────────────
        log_services = log_analysis.get("anomalous_services", [])
        if log_services:
            merged = list(dict.fromkeys(result.affected_services + log_services))
            result = result.model_copy(update={"affected_services": merged[:8]})

        # ── 4. LLM enrichment — performance narrative + bottleneck insight ────
        top_findings = result.findings[:5]
        findings_text = "\n".join(
            f"  • [{f.severity}] {f.type}: {f.summary}" for f in top_findings
        ) or "  • No anomalies detected."

        log_err_rate = log_analysis.get("error_rate_pct", 0)
        llm_prompt = (
            f"Provide performance narrative enrichment for metric analysis findings.\n\n"
            f"Incident: {incident_title} (severity={severity})\n"
            f"Service: {service_name}\n"
            f"Metrics analysed: {len(raw_metrics)} summaries\n"
            f"Log error rate: {log_err_rate}%\n"
            f"Engine findings:\n{findings_text}\n\n"
            f"Describe the performance anomalies in narrative form, identify the "
            f"primary bottleneck, list cross-metric correlations observed, and "
            f"provide a root-cause hint from the metric signals."
        )
        llm_result: MetricsAnalysisEnrichment | None = self.llm.generate_structured(
            prompt        = llm_prompt,
            schema        = MetricsAnalysisEnrichment,
            system_prompt = (
                "You are a metrics and observability expert performing SRE incident analysis. "
                "Describe the performance profile and identify the bottleneck resource."
            ),
            agent_name    = self.name,
        )

        state_dict = result.to_state_dict()

        # Merge LLM narrative into the analysis output
        if llm_result is not None:
            if llm_result.performance_narrative:
                state_dict["summary"] = llm_result.performance_narrative
            state_dict["bottleneck_assessment"] = llm_result.bottleneck_assessment
            state_dict["correlation_insights"]  = llm_result.correlation_insights
            if llm_result.root_cause_hint:
                state_dict["root_cause_hint"] = llm_result.root_cause_hint

        # ── 5. Persist to state ───────────────────────────────────────────────
        return {
            "raw_metrics":      raw_metrics[:20],
            "metrics_analysis": state_dict,
        }
