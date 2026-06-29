"""
Metrics Analysis Engine
───────────────────────
Orchestrates all five metric detectors, then runs a cross-correlation pass
to identify multi-metric patterns (saturation, GC pressure, cascade failure, …).

Two execution paths:
  ``analyze(metrics, incident)``            — real detection on backend metric summaries.
  ``mock_analysis(scenario, incident)``     — returns scenario-aware mock findings
                                              when the backend is unreachable.
"""

from __future__ import annotations

from typing import Any

from app.agents.metrics_analysis.detectors import (
    MetricStats,
    compute_metric_stats,
    detect_cpu_spikes,
    detect_error_spikes,
    detect_latency_increases,
    detect_memory_leaks,
    detect_throughput_drops,
)
from app.agents.metrics_analysis.types import MetricFinding, MetricsAnalysisResult

# ─────────────────────────────────────────────────────────────────────────────
# Mock data (pre-built MetricFinding dicts per incident scenario)
# ─────────────────────────────────────────────────────────────────────────────

_MOCK_FINDINGS: dict[str, list[dict[str, Any]]] = {
    "database": [
        {
            "type": "latency_increase", "severity": "CRITICAL",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 1,840ms vs baseline 42ms (+4,281%), peak 8,200ms",
            "confidence": 0.95, "baseline_value": 42.0, "current_value": 1840.0,
            "peak_value": 8200.0, "change_pct": 4281.0, "trend": "RISING",
            "threshold_used": 100.0,
        },
        {
            "type": "error_spike", "severity": "HIGH",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 12.6% vs baseline 0.3% (+4,100%)",
            "confidence": 0.93, "baseline_value": 0.3, "current_value": 12.6,
            "change_pct": 4100.0, "trend": "RISING", "threshold_used": 5.0,
        },
        {
            "type": "throughput_drop", "severity": "CRITICAL",
            "metric_name": "THROUGHPUT", "unit": "rps",
            "summary": "Throughput drop: 390 rps vs baseline 2,400 rps (-83.8%)",
            "confidence": 0.94, "baseline_value": 2400.0, "current_value": 390.0,
            "change_pct": -83.8, "trend": "FALLING", "threshold_used": -30.0,
        },
        {
            "type": "correlation", "severity": "CRITICAL",
            "metric_name": "MULTI",
            "summary": "Saturation pattern: DB pool exhaustion causing latency spike + throughput collapse",
            "confidence": 0.96, "correlated_metrics": ["RESPONSE_TIME", "THROUGHPUT", "ERROR_RATE"],
            "trend": "UNKNOWN",
        },
    ],
    "memory": [
        {
            "type": "memory_leak", "severity": "CRITICAL",
            "metric_name": "MEMORY_USAGE", "unit": "%",
            "summary": "Memory leak pattern: 98.1% and rising (min=62.0%, avg=72.0%)",
            "confidence": 0.96, "baseline_value": 62.0, "current_value": 98.1,
            "peak_value": 99.2, "change_pct": 58.2, "trend": "RISING",
            "duration_estimate": "ongoing", "threshold_used": 80.0,
        },
        {
            "type": "latency_increase", "severity": "HIGH",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 4,300ms GC pause vs baseline 80ms (+5,275%)",
            "confidence": 0.90, "baseline_value": 80.0, "current_value": 4300.0,
            "change_pct": 5275.0, "trend": "RISING", "threshold_used": 100.0,
        },
        {
            "type": "error_spike", "severity": "HIGH",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 8.4% vs baseline 0.2% (+4,100%)",
            "confidence": 0.88, "baseline_value": 0.2, "current_value": 8.4,
            "change_pct": 4100.0, "trend": "RISING", "threshold_used": 5.0,
        },
        {
            "type": "correlation", "severity": "CRITICAL",
            "metric_name": "MULTI",
            "summary": "GC pressure pattern: JVM heap exhaustion → GC pause spikes → request timeouts",
            "confidence": 0.94, "correlated_metrics": ["MEMORY_USAGE", "RESPONSE_TIME", "ERROR_RATE"],
            "trend": "UNKNOWN",
        },
    ],
    "cpu": [
        {
            "type": "cpu_spike", "severity": "CRITICAL",
            "metric_name": "CPU_USAGE", "unit": "%",
            "summary": "CPU spike: 97.3% vs baseline 45.0% (+116%), sustained near peak",
            "confidence": 0.97, "baseline_value": 45.0, "current_value": 97.3,
            "peak_value": 98.1, "change_pct": 116.2, "trend": "RISING",
            "duration_estimate": "ongoing", "threshold_used": 75.0,
        },
        {
            "type": "latency_increase", "severity": "CRITICAL",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 3,200ms vs baseline 55ms (+5,718%)",
            "confidence": 0.95, "baseline_value": 55.0, "current_value": 3200.0,
            "peak_value": 9800.0, "change_pct": 5718.2, "trend": "RISING",
            "threshold_used": 100.0,
        },
        {
            "type": "throughput_drop", "severity": "CRITICAL",
            "metric_name": "THROUGHPUT", "unit": "rps",
            "summary": "Throughput drop: 210 rps vs baseline 1,800 rps (-88.3%)",
            "confidence": 0.95, "baseline_value": 1800.0, "current_value": 210.0,
            "change_pct": -88.3, "trend": "FALLING", "threshold_used": -30.0,
        },
        {
            "type": "correlation", "severity": "CRITICAL",
            "metric_name": "MULTI",
            "summary": "CPU saturation: thread-pool starvation → latency spike + throughput collapse",
            "confidence": 0.97, "correlated_metrics": ["CPU_USAGE", "RESPONSE_TIME", "THROUGHPUT"],
            "trend": "UNKNOWN",
        },
    ],
    "network": [
        {
            "type": "latency_increase", "severity": "CRITICAL",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 9,800ms vs baseline 35ms (+27,900%), peak 29,400ms",
            "confidence": 0.97, "baseline_value": 35.0, "current_value": 9800.0,
            "peak_value": 29400.0, "change_pct": 27900.0, "trend": "RISING",
            "threshold_used": 100.0,
        },
        {
            "type": "error_spike", "severity": "CRITICAL",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 29.1% vs baseline 0.4% (+7,175%)",
            "confidence": 0.96, "baseline_value": 0.4, "current_value": 29.1,
            "change_pct": 7175.0, "trend": "RISING", "threshold_used": 5.0,
        },
        {
            "type": "throughput_drop", "severity": "CRITICAL",
            "metric_name": "THROUGHPUT", "unit": "rps",
            "summary": "Throughput drop: 540 rps vs baseline 3,200 rps (-83.1%)",
            "confidence": 0.95, "baseline_value": 3200.0, "current_value": 540.0,
            "change_pct": -83.1, "trend": "FALLING", "threshold_used": -30.0,
        },
    ],
    "deployment": [
        {
            "type": "error_spike", "severity": "CRITICAL",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 55.0% vs baseline 0.1% (+54,900%) — coincides with deploy",
            "confidence": 0.97, "baseline_value": 0.1, "current_value": 55.0,
            "peak_value": 55.0, "change_pct": 54900.0, "trend": "RISING",
            "threshold_used": 5.0,
        },
        {
            "type": "latency_increase", "severity": "HIGH",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 500ms vs baseline 48ms (+942%)",
            "confidence": 0.89, "baseline_value": 48.0, "current_value": 500.0,
            "change_pct": 942.0, "trend": "RISING", "threshold_used": 100.0,
        },
        {
            "type": "cpu_spike", "severity": "HIGH",
            "metric_name": "CPU_USAGE", "unit": "%",
            "summary": "CPU spike: 85% vs baseline 40% (+112%)",
            "confidence": 0.85, "baseline_value": 40.0, "current_value": 85.0,
            "change_pct": 112.0, "trend": "RISING", "threshold_used": 75.0,
        },
    ],
    "payment": [
        {
            "type": "latency_increase", "severity": "CRITICAL",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 15,200ms vs baseline 210ms (+7,138%), peak 31,200ms",
            "confidence": 0.96, "baseline_value": 210.0, "current_value": 15200.0,
            "peak_value": 31200.0, "change_pct": 7138.1, "trend": "RISING",
            "threshold_used": 100.0,
        },
        {
            "type": "error_spike", "severity": "HIGH",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 18.2% vs baseline 0.5% (+3,540%)",
            "confidence": 0.91, "baseline_value": 0.5, "current_value": 18.2,
            "change_pct": 3540.0, "trend": "RISING", "threshold_used": 5.0,
        },
        {
            "type": "throughput_drop", "severity": "HIGH",
            "metric_name": "THROUGHPUT", "unit": "rps",
            "summary": "Throughput drop: 85 rps vs baseline 420 rps (-79.8%)",
            "confidence": 0.92, "baseline_value": 420.0, "current_value": 85.0,
            "change_pct": -79.8, "trend": "FALLING", "threshold_used": -30.0,
        },
        {
            "type": "correlation", "severity": "CRITICAL",
            "metric_name": "MULTI",
            "summary": "Payment gateway cascade: timeout spike + error rate surge + throughput collapse",
            "confidence": 0.95, "correlated_metrics": ["RESPONSE_TIME", "ERROR_RATE", "THROUGHPUT"],
            "trend": "UNKNOWN",
        },
    ],
    "auth": [
        {
            "type": "error_spike", "severity": "CRITICAL",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 45.1% vs baseline 0.2% (+22,450%)",
            "confidence": 0.96, "baseline_value": 0.2, "current_value": 45.1,
            "change_pct": 22450.0, "trend": "RISING", "threshold_used": 5.0,
        },
        {
            "type": "latency_increase", "severity": "HIGH",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 280ms vs baseline 18ms (+1,456%)",
            "confidence": 0.88, "baseline_value": 18.0, "current_value": 280.0,
            "change_pct": 1456.0, "trend": "RISING", "threshold_used": 100.0,
        },
        {
            "type": "memory_leak", "severity": "MEDIUM",
            "metric_name": "MEMORY_USAGE", "unit": "%",
            "summary": "Memory elevated: 71% vs baseline 55% (+29%)",
            "confidence": 0.78, "baseline_value": 55.0, "current_value": 71.0,
            "change_pct": 29.0, "trend": "RISING", "threshold_used": 80.0,
        },
    ],
    "disk": [
        {
            "type": "error_spike", "severity": "CRITICAL",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 62.0% vs baseline 0.1% (+61,900%)",
            "confidence": 0.97, "baseline_value": 0.1, "current_value": 62.0,
            "peak_value": 62.0, "change_pct": 61900.0, "trend": "RISING",
            "threshold_used": 5.0,
        },
        {
            "type": "throughput_drop", "severity": "CRITICAL",
            "metric_name": "THROUGHPUT", "unit": "rps",
            "summary": "Throughput near-zero: 30 rps (baseline 1,200 rps, -97.5%)",
            "confidence": 0.97, "baseline_value": 1200.0, "current_value": 30.0,
            "change_pct": -97.5, "trend": "FALLING", "threshold_used": -30.0,
        },
    ],
    "service_degradation": [
        {
            "type": "latency_increase", "severity": "HIGH",
            "metric_name": "RESPONSE_TIME", "unit": "ms",
            "summary": "Latency spike: 1,200ms vs baseline 60ms (+1,900%)",
            "confidence": 0.88, "baseline_value": 60.0, "current_value": 1200.0,
            "change_pct": 1900.0, "trend": "RISING", "threshold_used": 100.0,
        },
        {
            "type": "error_spike", "severity": "HIGH",
            "metric_name": "ERROR_RATE", "unit": "%",
            "summary": "Error rate spike: 12.3% vs baseline 0.3% (+3,900%)",
            "confidence": 0.87, "baseline_value": 0.3, "current_value": 12.3,
            "change_pct": 3900.0, "trend": "RISING", "threshold_used": 5.0,
        },
        {
            "type": "throughput_drop", "severity": "HIGH",
            "metric_name": "THROUGHPUT", "unit": "rps",
            "summary": "Throughput drop: 620 rps vs baseline 1,500 rps (-58.7%)",
            "confidence": 0.86, "baseline_value": 1500.0, "current_value": 620.0,
            "change_pct": -58.7, "trend": "FALLING", "threshold_used": -30.0,
        },
    ],
}


# ─────────────────────────────────────────────────────────────────────────────
# Cross-correlation patterns
# ─────────────────────────────────────────────────────────────────────────────

def _correlate(
    cpu_f:    list[MetricFinding],
    mem_f:    list[MetricFinding],
    err_f:    list[MetricFinding],
    tput_f:   list[MetricFinding],
    lat_f:    list[MetricFinding],
) -> list[MetricFinding]:
    """
    Detect multi-metric correlation patterns that indicate specific failure modes.
    Returns additional ``MetricFinding`` objects of type ``correlation``.
    """
    findings: list[MetricFinding] = []
    has_cpu  = bool(cpu_f  and cpu_f[0].severity  in ("CRITICAL", "HIGH"))
    has_mem  = bool(mem_f  and mem_f[0].severity  in ("CRITICAL", "HIGH"))
    has_err  = bool(err_f  and err_f[0].severity  in ("CRITICAL", "HIGH", "MEDIUM"))
    has_tput = bool(tput_f and tput_f[0].severity in ("CRITICAL", "HIGH"))
    has_lat  = bool(lat_f  and lat_f[0].severity  in ("CRITICAL", "HIGH", "MEDIUM"))

    # Pattern 1: CPU saturation → request backpressure
    if has_cpu and has_tput and has_lat:
        findings.append(MetricFinding(
            type               = "correlation",
            severity           = "CRITICAL",
            metric_name        = "MULTI",
            summary            = (
                "CPU saturation pattern: high CPU → thread-pool starvation "
                "→ latency spike + throughput collapse"
            ),
            confidence         = 0.94,
            trend              = "UNKNOWN",
            correlated_metrics = ["CPU_USAGE", "RESPONSE_TIME", "THROUGHPUT"],
            evidence           = [
                {"cpu_current": cpu_f[0].current_value, "latency_current": lat_f[0].current_value},
            ],
        ))

    # Pattern 2: GC pressure (memory + latency without CPU saturation)
    elif has_mem and has_lat and not has_cpu:
        findings.append(MetricFinding(
            type               = "correlation",
            severity           = "CRITICAL",
            metric_name        = "MULTI",
            summary            = (
                "GC pressure pattern: JVM heap exhaustion → GC pause spikes "
                "→ application latency increases"
            ),
            confidence         = 0.92,
            trend              = "UNKNOWN",
            correlated_metrics = ["MEMORY_USAGE", "RESPONSE_TIME"],
            evidence           = [
                {"memory_current": mem_f[0].current_value, "latency_current": lat_f[0].current_value},
            ],
        ))

    # Pattern 3: Error cascade (error spike + throughput drop together)
    elif has_err and has_tput and not has_cpu:
        findings.append(MetricFinding(
            type               = "correlation",
            severity           = "HIGH",
            metric_name        = "MULTI",
            summary            = (
                "Error cascade pattern: elevated error rate causing retry storms "
                "→ throughput degradation"
            ),
            confidence         = 0.88,
            trend              = "UNKNOWN",
            correlated_metrics = ["ERROR_RATE", "THROUGHPUT"],
            evidence           = [
                {"error_rate": err_f[0].current_value, "throughput": tput_f[0].current_value},
            ],
        ))

    # Pattern 4: Full resource starvation
    if has_cpu and has_mem and has_lat:
        findings.append(MetricFinding(
            type               = "correlation",
            severity           = "CRITICAL",
            metric_name        = "MULTI",
            summary            = (
                "Full resource starvation: CPU + memory both critically high, "
                "causing severe latency degradation"
            ),
            confidence         = 0.96,
            trend              = "UNKNOWN",
            correlated_metrics = ["CPU_USAGE", "MEMORY_USAGE", "RESPONSE_TIME"],
        ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Engine
# ─────────────────────────────────────────────────────────────────────────────

class MetricsAnalysisEngine:
    """
    Orchestrates all five metric detectors + cross-correlation pass.

    Usage::

        engine = MetricsAnalysisEngine()

        # With real metric summaries from the backend:
        result = engine.analyze(metrics, incident_dict)

        # Without real data (backend unreachable):
        result = engine.mock_analysis("database", incident_dict)
    """

    # ── real analysis ─────────────────────────────────────────────────────────

    def analyze(
        self,
        metrics: list[dict[str, Any]],
        incident: dict[str, Any],
    ) -> MetricsAnalysisResult:
        """
        Run all five detectors on real metric summaries, then cross-correlate.
        """
        stats   = compute_metric_stats(metrics)
        log_ts  = incident.get("first_error_at")

        cpu_f   = detect_cpu_spikes(metrics)
        mem_f   = detect_memory_leaks(metrics)
        err_f   = detect_error_spikes(metrics)
        tput_f  = detect_throughput_drops(metrics)
        lat_f   = detect_latency_increases(metrics)
        corr_f  = _correlate(cpu_f, mem_f, err_f, tput_f, lat_f)

        all_findings = [*cpu_f, *mem_f, *err_f, *tput_f, *lat_f, *corr_f]

        _sev = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        all_findings.sort(key=lambda f: (_sev.get(f.severity, 9), -(f.change_pct or 0) if f.change_pct else 0))

        confidence  = self._compute_confidence(all_findings, real=True)
        summary     = self._build_summary(all_findings, stats)
        anomalies   = self._to_anomalies(all_findings)
        svc         = list(dict.fromkeys(s for f in all_findings for s in (f.affected_services or [])))

        return MetricsAnalysisResult(
            findings                  = all_findings,
            confidence                = confidence,
            summary                   = summary,
            cpu_spike_detected        = bool(cpu_f),
            memory_leak_detected      = bool(mem_f),
            error_spike_detected      = bool(err_f),
            throughput_drop_detected  = bool(tput_f),
            latency_increase_detected = bool(lat_f),
            cpu_spike        = cpu_f[0].change_pct  if cpu_f   else None,
            memory_spike     = mem_f[0].change_pct  if mem_f   else None,
            error_rate_spike = err_f[0].change_pct  if err_f   else None,
            latency_spike    = lat_f[0].change_pct  if lat_f   else None,
            throughput_drop  = tput_f[0].change_pct if tput_f  else None,
            incident_start_estimate = log_ts,
            affected_services       = svc[:6],
            total_metrics_analyzed  = stats.total,
            anomalies               = anomalies,
        )

    # ── mock analysis ─────────────────────────────────────────────────────────

    def mock_analysis(
        self,
        scenario: str,
        incident: dict[str, Any],
    ) -> MetricsAnalysisResult:
        """
        Return scenario-aware mock findings when no real metrics are available.
        """
        raw = _MOCK_FINDINGS.get(scenario, _MOCK_FINDINGS["service_degradation"])
        svc = incident.get("service_name") or incident.get("serviceName", "")

        findings: list[MetricFinding] = []
        for d in raw:
            data = dict(d)
            if svc and not d.get("affected_services"):
                data["affected_services"] = [svc]
            findings.append(MetricFinding(**data))

        type_set = {f.type for f in findings}
        confidence = self._compute_confidence(findings, real=False)
        summary    = self._build_summary_mock(findings)
        anomalies  = self._to_anomalies(findings)
        svcs       = list(dict.fromkeys(s for f in findings for s in (f.affected_services or [])))

        return MetricsAnalysisResult(
            findings                  = findings,
            confidence                = confidence,
            summary                   = summary,
            cpu_spike_detected        = "cpu_spike"        in type_set,
            memory_leak_detected      = "memory_leak"      in type_set,
            error_spike_detected      = "error_spike"      in type_set,
            throughput_drop_detected  = "throughput_drop"  in type_set,
            latency_increase_detected = "latency_increase" in type_set,
            cpu_spike        = next((f.change_pct for f in findings if f.type == "cpu_spike"),        None),
            memory_spike     = next((f.change_pct for f in findings if f.type == "memory_leak"),      None),
            error_rate_spike = next((f.change_pct for f in findings if f.type == "error_spike"),      None),
            latency_spike    = next((f.change_pct for f in findings if f.type == "latency_increase"), None),
            throughput_drop  = next((f.change_pct for f in findings if f.type == "throughput_drop"),  None),
            incident_start_estimate = incident.get("first_error_at"),
            affected_services       = svcs[:6],
            total_metrics_analyzed  = len(findings),
            anomalies               = anomalies,
        )

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _compute_confidence(findings: list[MetricFinding], real: bool) -> float:
        base = 0.82 if real else 0.70
        types_found = {f.type for f in findings if f.type != "correlation"}
        base += len(types_found) * 0.03
        crit = sum(1 for f in findings if f.severity == "CRITICAL")
        base += min(crit * 0.02, 0.08)
        return round(min(base, 0.97), 3)

    @staticmethod
    def _build_summary(findings: list[MetricFinding], stats: MetricStats) -> str:
        if not findings:
            return (
                f"Metrics analysis completed. {stats.total} metric(s) examined. "
                "No significant anomalies detected."
            )
        crit = sum(1 for f in findings if f.severity == "CRITICAL")
        high = sum(1 for f in findings if f.severity == "HIGH")
        parts = [f"Found {len(findings)} finding(s) ({crit} CRITICAL, {high} HIGH)"]
        non_corr = [f for f in findings if f.type != "correlation"]
        if non_corr:
            top = non_corr[0]
            parts.append(top.summary[:120])
        corr = [f for f in findings if f.type == "correlation"]
        if corr:
            parts.append(f"Correlation: {corr[0].summary[:100]}")
        return "; ".join(parts) + "."

    @staticmethod
    def _build_summary_mock(findings: list[MetricFinding]) -> str:
        crit = sum(1 for f in findings if f.severity == "CRITICAL")
        high = sum(1 for f in findings if f.severity == "HIGH")
        non_corr = [f for f in findings if f.type != "correlation"]
        top_line = non_corr[0].summary[:120] if non_corr else "Multiple metric anomalies detected"
        return (
            f"Found {len(findings)} metric finding(s) ({crit} CRITICAL, {high} HIGH). "
            f"{top_line}."
        )

    @staticmethod
    def _to_anomalies(findings: list[MetricFinding]) -> list[dict[str, Any]]:
        """Backward-compat: convert findings to the old anomaly dict format."""
        result: list[dict[str, Any]] = []
        for f in findings:
            if f.type == "correlation":
                continue
            result.append({
                "metric":     f.metric_name,
                "baseline":   f.baseline_value,
                "current":    f.current_value,
                "change_pct": f.change_pct,
            })
        return result
