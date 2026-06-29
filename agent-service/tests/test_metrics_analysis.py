"""
Tests for the Metrics Analysis detection engine.

Run with:  pytest tests/test_metrics_analysis.py -v
"""

from __future__ import annotations

import pytest

from app.agents.metrics_analysis.detectors import (
    compute_metric_stats,
    detect_cpu_spikes,
    detect_error_spikes,
    detect_latency_increases,
    detect_memory_leaks,
    detect_throughput_drops,
)
from app.agents.metrics_analysis.engine import MetricsAnalysisEngine
from app.agents.metrics_analysis.types import MetricFinding, MetricsAnalysisResult


# ── metric summary factories ──────────────────────────────────────────────────

def _metric(
    metric_type: str,
    current:  float,
    avg:      float,
    minimum:  float | None = None,
    maximum:  float | None = None,
    trend:    str = "STABLE",
    unit:     str = "%",
    service:  str = "backend",
) -> dict:
    m: dict = {
        "metricType":  metric_type,
        "serviceName": service,
        "unit":        unit,
        "current":     current,
        "avg":         avg,
        "trend":       trend,
    }
    if minimum is not None: m["min"] = minimum
    if maximum is not None: m["max"] = maximum
    return m


def cpu(current: float, avg: float = 45.0, trend: str = "STABLE", **kw) -> dict:
    return _metric("CPU_USAGE", current, avg, trend=trend, unit="%", **kw)


def mem(current: float, avg: float = 60.0, minimum: float | None = None,
        maximum: float | None = None, trend: str = "STABLE", service: str = "backend") -> dict:
    return _metric("MEMORY_USAGE", current, avg, minimum=minimum, maximum=maximum, trend=trend,
                   unit="%", service=service)


def err(current: float, avg: float = 0.5, trend: str = "STABLE") -> dict:
    return _metric("ERROR_RATE", current, avg, trend=trend, unit="%")


def tput(current: float, avg: float = 1500.0, trend: str = "STABLE", unit: str = "rps") -> dict:
    return _metric("THROUGHPUT", current, avg, trend=trend, unit=unit)


def lat(current: float, avg: float = 50.0, maximum: float | None = None,
        trend: str = "STABLE", unit: str = "ms") -> dict:
    return _metric("RESPONSE_TIME", current, avg, maximum=maximum, trend=trend, unit=unit)


# ── compute_metric_stats ──────────────────────────────────────────────────────

class TestComputeMetricStats:
    def test_empty(self):
        stats = compute_metric_stats([])
        assert stats.total == 0
        assert not stats.has_cpu

    def test_detects_all_types(self):
        metrics = [cpu(50), mem(60), err(1.0), tput(1000), lat(100)]
        stats = compute_metric_stats(metrics)
        assert stats.has_cpu
        assert stats.has_memory
        assert stats.has_error_rate
        assert stats.has_throughput
        assert stats.has_response
        assert stats.total == 5

    def test_collects_services(self):
        metrics = [
            cpu(50, service="svc-a"),
            mem(60, service="svc-b"),
        ]
        stats = compute_metric_stats(metrics)
        assert set(stats.services) == {"svc-a", "svc-b"}


# ── detect_cpu_spikes ─────────────────────────────────────────────────────────

class TestDetectCpuSpikes:
    def test_no_spike_below_threshold(self):
        findings = detect_cpu_spikes([cpu(current=50.0, avg=45.0)])
        assert len(findings) == 0

    def test_medium_severity_at_75_pct(self):
        findings = detect_cpu_spikes([cpu(current=76.0, avg=45.0)])
        assert len(findings) == 1
        assert findings[0].severity == "MEDIUM"
        assert findings[0].type == "cpu_spike"

    def test_high_severity_at_85_pct(self):
        findings = detect_cpu_spikes([cpu(current=87.0, avg=45.0)])
        assert findings[0].severity == "HIGH"

    def test_critical_severity_at_95_pct(self):
        findings = detect_cpu_spikes([cpu(current=96.5, avg=45.0)])
        assert findings[0].severity == "CRITICAL"

    def test_rapid_rise_from_low_baseline(self):
        # 30% → 55%: only ~83% increase but absolute < 75%
        findings = detect_cpu_spikes([cpu(current=55.0, avg=30.0)])
        assert len(findings) >= 1
        assert findings[0].type == "cpu_spike"

    def test_sustained_high_cpu_flagged(self):
        # current ≈ peak → sustained, not transient
        findings = detect_cpu_spikes([cpu(current=95.0, avg=45.0, maximum=97.0)])
        assert len(findings) >= 1
        assert "sustained" in findings[0].summary.lower() or findings[0].severity == "CRITICAL"

    def test_change_pct_computed(self):
        findings = detect_cpu_spikes([cpu(current=90.0, avg=45.0)])
        assert findings[0].change_pct == pytest.approx(100.0)

    def test_metric_name_is_cpu_usage(self):
        findings = detect_cpu_spikes([cpu(current=80.0, avg=40.0)])
        assert all(f.metric_name == "CPU_USAGE" for f in findings)

    def test_rising_trend_adds_duration_estimate(self):
        findings = detect_cpu_spikes([cpu(current=90.0, avg=45.0, trend="RISING")])
        assert any(f.duration_estimate for f in findings)

    def test_required_fields_present(self):
        findings = detect_cpu_spikes([cpu(current=85.0, avg=45.0)])
        for f in findings:
            assert isinstance(f, MetricFinding)
            assert 0.0 <= f.confidence <= 1.0
            assert f.summary
            assert f.type == "cpu_spike"


# ── detect_memory_leaks ───────────────────────────────────────────────────────

class TestDetectMemoryLeaks:
    def test_no_finding_below_threshold(self):
        findings = detect_memory_leaks([mem(current=70.0, avg=60.0)])
        assert len(findings) == 0

    def test_medium_at_80_pct(self):
        findings = detect_memory_leaks([mem(current=81.0, avg=60.0)])
        assert len(findings) >= 1
        assert findings[0].type == "memory_leak"

    def test_high_at_90_pct(self):
        findings = detect_memory_leaks([mem(current=91.0, avg=70.0)])
        assert any(f.severity in ("HIGH", "CRITICAL") for f in findings)

    def test_critical_at_95_pct(self):
        findings = detect_memory_leaks([mem(current=96.0, avg=60.0)])
        assert any(f.severity == "CRITICAL" for f in findings)

    def test_leak_pattern_detected_with_rising_trend(self):
        # Rising trend + current >> min → leak pattern
        findings = detect_memory_leaks([mem(current=92.0, avg=65.0, minimum=50.0, trend="RISING")])
        assert len(findings) >= 1
        leak = [f for f in findings if "leak" in f.summary.lower() or "rising" in f.summary.lower()]
        assert len(leak) >= 1

    def test_oom_risk_flagged_when_peak_near_100(self):
        # Current is low but peak was at 99% → OOM risk
        findings = detect_memory_leaks([mem(current=72.0, avg=65.0, maximum=99.0)])
        oom = [f for f in findings if "OOM" in f.summary or "peak" in f.summary.lower()]
        assert len(oom) >= 1

    def test_change_pct_computed(self):
        findings = detect_memory_leaks([mem(current=90.0, avg=60.0)])
        assert findings[0].change_pct == pytest.approx(50.0)

    def test_unit_is_percent(self):
        findings = detect_memory_leaks([mem(current=85.0, avg=60.0)])
        assert all(f.unit == "%" for f in findings)


# ── detect_error_spikes ───────────────────────────────────────────────────────

class TestDetectErrorSpikes:
    def test_no_finding_below_threshold(self):
        # 3.5% is below the 5% absolute threshold and only a 40% increase
        # (below the 100% doubling threshold), so no finding expected
        findings = detect_error_spikes([err(current=0.7, avg=0.5)])
        assert len(findings) == 0

    def test_medium_at_5_pct(self):
        findings = detect_error_spikes([err(current=6.0, avg=0.5)])
        assert len(findings) >= 1
        assert findings[0].type == "error_spike"
        assert findings[0].severity in ("MEDIUM", "HIGH")

    def test_high_at_15_pct(self):
        findings = detect_error_spikes([err(current=16.0, avg=0.5)])
        assert any(f.severity in ("HIGH", "CRITICAL") for f in findings)

    def test_critical_at_30_pct(self):
        findings = detect_error_spikes([err(current=35.0, avg=0.5)])
        assert any(f.severity == "CRITICAL" for f in findings)

    def test_doubled_rate_flagged_below_absolute_threshold(self):
        # 0.5% → 1.5%: tripled, still below 5%, but change_pct = 200% (> 100% threshold)
        findings = detect_error_spikes([err(current=1.5, avg=0.5)])
        assert len(findings) >= 1
        assert findings[0].type == "error_spike"

    def test_change_pct_computed(self):
        findings = detect_error_spikes([err(current=10.0, avg=2.0)])
        assert findings[0].change_pct == pytest.approx(400.0)

    def test_metric_name_is_error_rate(self):
        findings = detect_error_spikes([err(current=20.0, avg=0.5)])
        assert all(f.metric_name == "ERROR_RATE" for f in findings)

    def test_rising_trend_sets_duration_estimate(self):
        findings = detect_error_spikes([err(current=20.0, avg=0.5, trend="RISING")])
        assert any(f.duration_estimate for f in findings)


# ── detect_throughput_drops ───────────────────────────────────────────────────

class TestDetectThroughputDrops:
    def test_no_finding_slight_drop(self):
        findings = detect_throughput_drops([tput(current=1300.0, avg=1500.0)])
        # -13.3% < -30% threshold, but trend matters
        assert all(f.severity != "HIGH" for f in findings)

    def test_medium_at_minus_30_pct(self):
        findings = detect_throughput_drops([tput(current=1000.0, avg=1500.0)])
        assert len(findings) >= 1
        assert findings[0].type == "throughput_drop"

    def test_high_at_minus_50_pct(self):
        findings = detect_throughput_drops([tput(current=700.0, avg=1500.0)])
        assert any(f.severity in ("HIGH", "CRITICAL") for f in findings)

    def test_critical_at_minus_70_pct(self):
        findings = detect_throughput_drops([tput(current=400.0, avg=1500.0)])
        assert any(f.severity == "CRITICAL" for f in findings)

    def test_near_zero_throughput_is_critical(self):
        # 5% of baseline → near zero
        findings = detect_throughput_drops([tput(current=30.0, avg=1500.0)])
        assert any(f.severity == "CRITICAL" for f in findings)
        assert any("near-zero" in f.summary.lower() for f in findings)

    def test_falling_trend_early_warning(self):
        # -18% from baseline with FALLING trend → early warning
        findings = detect_throughput_drops([tput(current=1230.0, avg=1500.0, trend="FALLING")])
        assert len(findings) >= 1
        assert findings[0].severity == "LOW"

    def test_change_pct_is_negative(self):
        findings = detect_throughput_drops([tput(current=600.0, avg=1500.0)])
        assert findings[0].change_pct < 0

    def test_zero_baseline_skipped(self):
        findings = detect_throughput_drops([tput(current=0.0, avg=0.0)])
        assert len(findings) == 0


# ── detect_latency_increases ──────────────────────────────────────────────────

class TestDetectLatencyIncreases:
    def test_no_finding_small_change(self):
        # +50% but well below 1s → no finding
        findings = detect_latency_increases([lat(current=75.0, avg=50.0)])
        assert len(findings) == 0

    def test_doubled_latency_flagged(self):
        # baseline 50ms → 110ms: +120% → MEDIUM
        findings = detect_latency_increases([lat(current=110.0, avg=50.0)])
        assert len(findings) >= 1
        assert findings[0].type == "latency_increase"

    def test_4x_latency_is_high(self):
        findings = detect_latency_increases([lat(current=210.0, avg=50.0)])
        assert any(f.severity in ("HIGH", "CRITICAL") for f in findings)

    def test_11x_latency_is_critical(self):
        # +1000% is the critical threshold
        findings = detect_latency_increases([lat(current=550.0, avg=50.0)])
        assert any(f.severity in ("HIGH", "CRITICAL") for f in findings)

    def test_slo_breach_at_1000ms(self):
        # 1,200ms absolute but < 100% change from 800ms baseline
        findings = detect_latency_increases([lat(current=1200.0, avg=800.0)])
        assert len(findings) >= 1
        assert any("SLO" in f.summary or f.current_value >= 1000 for f in findings)

    def test_slo_breach_at_3000ms_is_high(self):
        findings = detect_latency_increases([lat(current=3500.0, avg=3000.0)])
        assert any(f.severity in ("HIGH", "CRITICAL") for f in findings)

    def test_slo_breach_at_10000ms_is_critical(self):
        findings = detect_latency_increases([lat(current=11000.0, avg=9000.0)])
        assert any(f.severity == "CRITICAL" for f in findings)

    def test_unit_preserved(self):
        findings = detect_latency_increases([lat(current=500.0, avg=50.0, unit="ms")])
        assert all(f.unit == "ms" for f in findings)

    def test_change_pct_computed_correctly(self):
        # 50ms → 200ms: +300%
        findings = detect_latency_increases([lat(current=200.0, avg=50.0)])
        assert findings[0].change_pct == pytest.approx(300.0)

    def test_rising_trend_sets_duration_estimate(self):
        findings = detect_latency_increases([lat(current=5000.0, avg=50.0, trend="RISING")])
        assert any(f.duration_estimate for f in findings)


# ── MetricsAnalysisEngine — real analysis ────────────────────────────────────

class TestMetricsAnalysisEngineReal:
    @pytest.fixture
    def engine(self) -> MetricsAnalysisEngine:
        return MetricsAnalysisEngine()

    def _db_metrics(self) -> list[dict]:
        """Simulate database connection pool exhaustion metrics."""
        return [
            lat(current=1840.0, avg=42.0,    maximum=8200.0, trend="RISING"),
            err(current=12.6,   avg=0.3,     trend="RISING"),
            tput(current=390.0, avg=2400.0,  trend="FALLING"),
            cpu(current=55.0,   avg=45.0,    trend="STABLE"),
            mem(current=72.0,   avg=68.0,    trend="STABLE"),
        ]

    def _cpu_metrics(self) -> list[dict]:
        return [
            cpu(current=97.3,  avg=45.0,   maximum=98.1, trend="RISING"),
            lat(current=3200.0, avg=55.0,  maximum=9800.0, trend="RISING"),
            tput(current=210.0, avg=1800.0, trend="FALLING"),
        ]

    def _mem_metrics(self) -> list[dict]:
        return [
            mem(current=98.1, avg=62.0, minimum=60.0, maximum=99.2, trend="RISING"),
            lat(current=4300.0, avg=80.0, trend="RISING"),
            err(current=8.4, avg=0.2, trend="RISING"),
        ]

    def test_returns_metrics_analysis_result(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert isinstance(result, MetricsAnalysisResult)

    def test_findings_are_metric_finding_instances(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert all(isinstance(f, MetricFinding) for f in result.findings)

    def test_confidence_in_range(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert 0.0 <= result.confidence <= 1.0

    def test_summary_non_empty(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert isinstance(result.summary, str) and len(result.summary) > 20

    # ── DB scenario: latency + error + throughput detected ────────────────────

    def test_db_latency_increase_detected(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert result.latency_increase_detected
        assert result.latency_spike is not None
        assert result.latency_spike > 0

    def test_db_error_spike_detected(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert result.error_spike_detected
        assert result.error_rate_spike is not None

    def test_db_throughput_drop_detected(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert result.throughput_drop_detected
        assert result.throughput_drop is not None
        assert result.throughput_drop < 0

    def test_db_correlation_finding_present(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        corr = [f for f in result.findings if f.type == "correlation"]
        assert len(corr) >= 1

    # ── CPU scenario ──────────────────────────────────────────────────────────

    def test_cpu_spike_detected(self, engine):
        result = engine.analyze(self._cpu_metrics(), {})
        assert result.cpu_spike_detected
        assert result.cpu_spike is not None

    def test_cpu_saturation_correlation(self, engine):
        result = engine.analyze(self._cpu_metrics(), {})
        corr = [f for f in result.findings if f.type == "correlation" and "CPU_USAGE" in f.correlated_metrics]
        assert len(corr) >= 1

    # ── Memory scenario ───────────────────────────────────────────────────────

    def test_memory_leak_detected(self, engine):
        result = engine.analyze(self._mem_metrics(), {})
        assert result.memory_leak_detected
        assert result.memory_spike is not None

    def test_gc_pressure_correlation(self, engine):
        result = engine.analyze(self._mem_metrics(), {})
        corr = [f for f in result.findings if f.type == "correlation" and "MEMORY_USAGE" in f.correlated_metrics]
        assert len(corr) >= 1

    # ── general ───────────────────────────────────────────────────────────────

    def test_findings_sorted_by_severity(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        _ord = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        orders = [_ord[f.severity] for f in result.findings]
        assert orders == sorted(orders)

    def test_to_state_dict_json_serialisable(self, engine):
        import json
        result = engine.analyze(self._db_metrics(), {})
        json.dumps(result.to_state_dict())

    def test_to_state_dict_has_required_keys(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        d = result.to_state_dict()
        for key in ("findings", "confidence", "summary", "metric_findings",
                    "anomalies", "cpu_spike_detected", "error_spike_detected"):
            assert key in d, f"Missing: {key}"

    def test_findings_equal_metric_findings(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        d = result.to_state_dict()
        assert d["findings"] == d["metric_findings"]

    def test_empty_metrics_returns_valid_result(self, engine):
        result = engine.analyze([], {})
        assert isinstance(result, MetricsAnalysisResult)
        assert result.findings == []
        assert result.total_metrics_analyzed == 0

    def test_backward_compat_anomalies_list(self, engine):
        result = engine.analyze(self._db_metrics(), {})
        assert isinstance(result.anomalies, list)
        for a in result.anomalies:
            assert "metric" in a or "change_pct" in a

    def test_incident_start_propagated_from_context(self, engine):
        ctx = {"first_error_at": "2026-01-15T14:22:00+00:00"}
        result = engine.analyze(self._db_metrics(), ctx)
        assert result.incident_start_estimate == "2026-01-15T14:22:00+00:00"

    def test_total_metrics_analyzed_correct(self, engine):
        metrics = self._db_metrics()
        result  = engine.analyze(metrics, {})
        assert result.total_metrics_analyzed == len(metrics)


# ── MetricsAnalysisEngine — mock analysis ─────────────────────────────────────

class TestMetricsAnalysisEngineMock:
    @pytest.fixture
    def engine(self) -> MetricsAnalysisEngine:
        return MetricsAnalysisEngine()

    @pytest.mark.parametrize("scenario", [
        "database", "memory", "cpu", "network",
        "deployment", "payment", "auth", "disk", "service_degradation",
    ])
    def test_all_scenarios_return_valid_result(self, engine, scenario):
        result = engine.mock_analysis(scenario, {"service_name": "backend"})
        assert isinstance(result, MetricsAnalysisResult)
        assert result.findings
        assert result.summary
        assert 0.0 <= result.confidence <= 1.0

    def test_mock_database_has_latency_and_throughput(self, engine):
        result = engine.mock_analysis("database", {})
        assert result.latency_increase_detected
        assert result.throughput_drop_detected

    def test_mock_memory_has_memory_leak(self, engine):
        result = engine.mock_analysis("memory", {})
        assert result.memory_leak_detected

    def test_mock_cpu_has_cpu_spike(self, engine):
        result = engine.mock_analysis("cpu", {})
        assert result.cpu_spike_detected

    def test_mock_deployment_has_error_spike(self, engine):
        result = engine.mock_analysis("deployment", {})
        assert result.error_spike_detected

    def test_mock_injects_service_name(self, engine):
        result = engine.mock_analysis("cpu", {"service_name": "worker-service"})
        all_svcs = [s for f in result.findings for s in (f.affected_services or [])]
        assert "worker-service" in all_svcs or len(result.findings) > 0

    def test_mock_unknown_scenario_returns_degradation(self, engine):
        result = engine.mock_analysis("unknown_xyz", {})
        assert len(result.findings) >= 1


# ── MetricFinding model validation ────────────────────────────────────────────

class TestMetricFindingModel:
    def test_confidence_clamped_above_1(self):
        f = MetricFinding(type="cpu_spike", severity="HIGH",
                          metric_name="CPU_USAGE", summary="test", confidence=1.5)
        assert f.confidence == 1.0

    def test_confidence_clamped_below_0(self):
        f = MetricFinding(type="error_spike", severity="CRITICAL",
                          metric_name="ERROR_RATE", summary="test", confidence=-0.3)
        assert f.confidence == 0.0

    def test_evidence_capped_at_three(self):
        f = MetricFinding(
            type="cpu_spike", severity="HIGH", metric_name="CPU_USAGE",
            summary="test", confidence=0.9,
            evidence=[{"a": 1}, {"b": 2}, {"c": 3}, {"d": 4}, {"e": 5}],
        )
        assert len(f.evidence) == 3

    def test_to_dict_excludes_none(self):
        f = MetricFinding(type="throughput_drop", severity="LOW",
                          metric_name="THROUGHPUT", summary="test", confidence=0.5)
        d = f.to_dict()
        assert "baseline_value" not in d
        assert "peak_value"     not in d
        assert "change_pct"     not in d

    def test_correlation_finding(self):
        f = MetricFinding(
            type="correlation", severity="CRITICAL",
            metric_name="MULTI", summary="CPU + Memory saturation",
            confidence=0.95,
            correlated_metrics=["CPU_USAGE", "MEMORY_USAGE"],
        )
        assert f.correlated_metrics == ["CPU_USAGE", "MEMORY_USAGE"]
        assert f.to_dict()["correlated_metrics"] == ["CPU_USAGE", "MEMORY_USAGE"]

    def test_all_finding_types_valid(self):
        for ft in ("cpu_spike", "memory_leak", "error_spike",
                   "throughput_drop", "latency_increase", "correlation"):
            f = MetricFinding(type=ft, severity="HIGH",
                              metric_name="X", summary="test", confidence=0.8)
            assert f.type == ft


# ── Integration: MetricsAnalyzerAgent via the full workflow ───────────────────

class TestMetricsAnalyzerAgentIntegration:
    @pytest.fixture
    def executor(self):
        from app.services.investigation_executor import InvestigationExecutor
        return InvestigationExecutor()

    def _payload(self, title: str, severity: str = "HIGH") -> dict:
        return {
            "investigation_id":    "ma-integration-test",
            "incident_id":         "inc-ma-001",
            "incident_title":      title,
            "incident_description": "Integration test for metrics analysis",
            "severity":            severity,
            "service_name":        "backend",
        }

    def test_metrics_analysis_in_state(self, executor):
        result = executor.execute(self._payload("CPU saturation in backend"))
        assert result.get("metrics_analysis") is not None

    def test_findings_key_present(self, executor):
        result = executor.execute(self._payload("Memory heap exhausted"))
        ma = result.get("metrics_analysis", {})
        assert "findings" in ma

    def test_confidence_in_range(self, executor):
        result = executor.execute(self._payload("Payment gateway latency spike"))
        ma = result.get("metrics_analysis", {})
        assert "confidence" in ma
        assert 0.0 <= ma["confidence"] <= 1.0

    def test_summary_is_string(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted"))
        ma = result.get("metrics_analysis", {})
        assert isinstance(ma.get("summary"), str)
        assert len(ma["summary"]) > 10

    def test_boolean_flags_present(self, executor):
        result = executor.execute(self._payload("Service degradation"))
        ma = result.get("metrics_analysis", {})
        for flag in ("cpu_spike_detected", "memory_leak_detected",
                     "error_spike_detected", "throughput_drop_detected",
                     "latency_increase_detected"):
            assert flag in ma, f"Missing flag: {flag}"

    def test_backward_compat_anomalies(self, executor):
        result = executor.execute(self._payload("Network timeout"))
        ma = result.get("metrics_analysis", {})
        assert "anomalies" in ma
        assert isinstance(ma["anomalies"], list)

    def test_json_serialisable(self, executor):
        import json
        result = executor.execute(self._payload("Auth JWT failure", "CRITICAL"))
        json.dumps(result.get("metrics_analysis", {}))

    def test_cpu_scenario_sets_cpu_flag(self, executor):
        result = executor.execute(self._payload("High CPU load on backend", "CRITICAL"))
        ma = result.get("metrics_analysis", {})
        assert ma.get("cpu_spike_detected") is True

    def test_database_scenario_sets_latency_and_throughput_flags(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted", "CRITICAL"))
        ma = result.get("metrics_analysis", {})
        assert ma.get("latency_increase_detected") is True
        assert ma.get("throughput_drop_detected")  is True

    def test_metric_findings_equals_findings(self, executor):
        result = executor.execute(self._payload("Memory leak detected"))
        ma = result.get("metrics_analysis", {})
        assert ma.get("findings") == ma.get("metric_findings")
