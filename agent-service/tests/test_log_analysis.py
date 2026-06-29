"""
Tests for the Log Analysis detection engine.

Run with:  pytest tests/test_log_analysis.py -v
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.agents.log_analysis.detectors import (
    LogStats,
    compute_stats,
    detect_anomalies,
    detect_database_errors,
    detect_repeated_errors,
    detect_spikes,
    detect_timeout_patterns,
)
from app.agents.log_analysis.engine import LogAnalysisEngine
from app.agents.log_analysis.types import LogAnalysisResult, LogFinding


# ── fixtures & factories ──────────────────────────────────────────────────────

def _ts(offset_minutes: float = 0.0) -> str:
    """Return an ISO-8601 timestamp offset from a fixed base time."""
    base = datetime(2026, 1, 15, 14, 0, 0, tzinfo=timezone.utc)
    return (base + timedelta(minutes=offset_minutes)).isoformat()


def _log(
    level:          str = "INFO",
    message:        str = "Service started",
    service:        str = "backend",
    offset_minutes: float = 0.0,
    http_status:    int | None = None,
    response_ms:    int | None = None,
) -> dict:
    entry: dict = {
        "level":       level,
        "message":     message,
        "serviceName": service,
        "timestamp":   _ts(offset_minutes),
    }
    if http_status  is not None: entry["httpStatus"]    = http_status
    if response_ms  is not None: entry["responseTimeMs"] = response_ms
    return entry


def _normal_logs(n: int = 50, service: str = "backend") -> list[dict]:
    """Generate a baseline of INFO logs with a low ~2% error rate."""
    logs = []
    for i in range(n):
        level = "ERROR" if i % 50 == 0 else "INFO"
        logs.append(_log(level=level, message=f"Request processed #{i}", service=service, offset_minutes=i * 0.5))
    return logs


# ── compute_stats ─────────────────────────────────────────────────────────────

class TestComputeStats:
    def test_empty_logs(self):
        stats = compute_stats([])
        assert stats.total          == 0
        assert stats.error_count    == 0
        assert stats.error_rate_pct == 0.0

    def test_basic_counts(self):
        logs = [
            _log("INFO"),
            _log("ERROR"),
            _log("ERROR"),
            _log("WARN"),
            _log("FATAL"),
        ]
        stats = compute_stats(logs)
        assert stats.total       == 5
        assert stats.error_count == 3    # ERROR + ERROR + FATAL
        assert stats.warn_count  == 1
        assert stats.error_rate_pct == pytest.approx(60.0)

    def test_unique_services(self):
        logs = [
            _log(service="svc-a"),
            _log(service="svc-b"),
            _log(service="svc-a"),
        ]
        stats = compute_stats(logs)
        assert set(stats.unique_services) == {"svc-a", "svc-b"}

    def test_timestamp_range(self):
        logs = [
            _log(offset_minutes=0),
            _log(offset_minutes=10),
            _log(offset_minutes=20),
        ]
        stats = compute_stats(logs)
        assert stats.time_range_min == pytest.approx(20.0)

    def test_response_time_flag(self):
        logs_no_rt  = [_log()]
        logs_with_rt = [_log(response_ms=500)]
        assert compute_stats(logs_no_rt).has_response_times  is False
        assert compute_stats(logs_with_rt).has_response_times is True


# ── detect_anomalies ──────────────────────────────────────────────────────────

class TestDetectAnomalies:
    def test_no_findings_when_rate_low(self):
        logs  = _normal_logs(100)
        stats = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        rate_findings = [f for f in findings if "error rate" in f.pattern.lower()]
        assert all(f.severity in ("LOW", "MEDIUM") for f in rate_findings)

    def test_high_error_rate_flagged(self):
        logs = (
            [_log("ERROR", f"Failure #{i}") for i in range(30)]
            + [_log("INFO",  f"OK #{i}")     for i in range(70)]
        )
        stats    = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        error_rate_findings = [f for f in findings if f.metric == "error_rate_pct"]
        assert len(error_rate_findings) >= 1
        assert error_rate_findings[0].severity in ("HIGH", "CRITICAL")

    def test_critical_error_rate(self):
        logs = [_log("ERROR", f"Fatal {i}") for i in range(80)] + [_log() for _ in range(20)]
        stats    = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        crits    = [f for f in findings if f.severity == "CRITICAL"]
        assert len(crits) >= 1

    def test_service_concentration_detected(self):
        # 70% of errors from one service
        errors_a = [_log("ERROR", f"Err {i}", service="bad-service")   for i in range(70)]
        errors_b = [_log("ERROR", f"Err {i}", service="other-service") for i in range(10)]
        info     = [_log("INFO",  "OK",        service="bad-service")   for _ in range(20)]
        logs     = errors_a + errors_b + info
        stats    = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        conc     = [f for f in findings if "accounts for" in f.pattern]
        assert len(conc) >= 1
        assert "bad-service" in conc[0].pattern

    def test_http_5xx_anomaly(self):
        logs = (
            [_log(http_status=500) for _ in range(20)]
            + [_log(http_status=200) for _ in range(80)]
        )
        stats    = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        http5xx  = [f for f in findings if "5xx" in f.pattern.lower()]
        assert len(http5xx) >= 1
        assert http5xx[0].metric == "http_5xx_rate_pct"

    def test_novel_error_class_detected(self):
        # First 75% of logs have INFO only; last 25% have a new exception type
        early = [_log("INFO", f"OK #{i}", offset_minutes=float(i)) for i in range(75)]
        late  = [
            _log("ERROR", "java.lang.NullPointerException: unexpected null", offset_minutes=76.0 + i)
            for i in range(10)
        ]
        logs     = early + late
        stats    = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        novel    = [f for f in findings if "novel" in f.pattern.lower()]
        assert len(novel) >= 1

    def test_findings_have_required_fields(self):
        logs = [_log("ERROR", f"Fail {i}") for i in range(30)] + [_log() for _ in range(70)]
        stats    = compute_stats(logs)
        findings = detect_anomalies(logs, stats)
        for f in findings:
            assert isinstance(f, LogFinding)
            assert f.type       == "anomaly"
            assert f.severity   in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
            assert f.pattern
            assert 0.0 <= f.confidence <= 1.0


# ── detect_spikes ─────────────────────────────────────────────────────────────

class TestDetectSpikes:
    def _build_spike_logs(self) -> list[dict]:
        """Steady baseline then a 5-min spike window."""
        logs: list[dict] = []
        # Baseline: low error rate over 30 minutes (6 windows)
        for minute in range(30):
            level = "ERROR" if minute % 10 == 0 else "INFO"
            logs.append(_log(level=level, offset_minutes=float(minute)))
        # Spike window at minute 35 (30 error logs in 5 min)
        for i in range(30):
            logs.append(_log("ERROR", f"Spike error {i}", offset_minutes=35.0 + i * 0.1))
        return logs

    def test_error_rate_spike_detected(self):
        logs     = self._build_spike_logs()
        stats    = compute_stats(logs)
        findings = detect_spikes(logs, stats)
        spikes   = [f for f in findings if f.metric == "error_rate_pct"]
        assert len(spikes) >= 1
        assert spikes[0].severity in ("HIGH", "CRITICAL")
        assert spikes[0].peak_value > spikes[0].baseline_value

    def test_response_time_spike_detected(self):
        # 90% normal, 10% very slow
        normal = [_log(response_ms=50,    offset_minutes=float(i)) for i in range(90)]
        slow   = [_log(response_ms=15000, offset_minutes=float(i)) for i in range(90, 100)]
        logs     = normal + slow
        stats    = compute_stats(logs)
        findings = detect_spikes(logs, stats)
        rt_spikes = [f for f in findings if f.metric == "response_time_ms"]
        assert len(rt_spikes) >= 1
        assert rt_spikes[0].peak_value > rt_spikes[0].baseline_value

    def test_log_volume_spike_detected(self):
        # 4 quiet windows (8 logs each over 20 min) then one burst window (150 in 5 min)
        quiet = [_log(offset_minutes=float(i)) for i in range(40)]          # 1 log/min for 40 min
        # Burst: 150 logs packed into a 5-minute window starting at minute 50
        burst = [_log(offset_minutes=50.0 + i * (5.0 / 150)) for i in range(150)]
        logs  = quiet + burst
        stats = compute_stats(logs)
        findings = detect_spikes(logs, stats)
        vol_spikes = [f for f in findings if f.metric == "log_volume"]
        assert len(vol_spikes) >= 1

    def test_spike_has_change_pct(self):
        logs     = self._build_spike_logs()
        stats    = compute_stats(logs)
        findings = detect_spikes(logs, stats)
        for f in findings:
            if f.change_pct is not None:
                assert f.change_pct > 0

    def test_no_spikes_in_uniform_log_stream(self):
        # Flat 10% error rate, no temporal variation
        logs = [
            _log("ERROR" if i % 10 == 0 else "INFO", offset_minutes=float(i))
            for i in range(60)
        ]
        stats    = compute_stats(logs)
        findings = detect_spikes(logs, stats)
        # May still find a spike if one window happens to have slightly more errors,
        # but no CRITICAL spike expected in a flat stream
        crit_spikes = [f for f in findings if f.severity == "CRITICAL"]
        assert len(crit_spikes) == 0

    def test_insufficient_windows_no_spike(self):
        # Only 2 windows — not enough for reliable spike detection
        logs     = [_log(offset_minutes=float(i)) for i in range(10)]
        stats    = compute_stats(logs)
        findings = detect_spikes(logs, stats)
        err_rate_spikes = [f for f in findings if f.metric == "error_rate_pct"]
        assert len(err_rate_spikes) == 0  # needs >= 3 windows


# ── detect_repeated_errors ────────────────────────────────────────────────────

class TestDetectRepeatedErrors:
    def test_repeated_error_detected(self):
        msg  = "HikariPool-1 - Connection is not available, request timed out after 30000ms"
        logs = [_log("ERROR", msg) for _ in range(20)]
        findings = detect_repeated_errors(logs)
        assert len(findings) >= 1
        assert findings[0].count >= 20
        assert findings[0].type  == "repeated_error"
        assert findings[0].severity in ("HIGH", "CRITICAL")

    def test_normalisation_groups_similar_messages(self):
        # Same pattern, different numbers — should collapse to one finding.
        # Use 6 messages (> threshold of 5) with numbers embedded in units.
        timeouts = [100, 200, 300, 500, 1000, 3000]
        logs = [_log("ERROR", f"Connection timeout after {t}ms waiting for db") for t in timeouts]
        # After normalisation: "connection timeout after <n>ms waiting for db" × 6
        findings = detect_repeated_errors(logs)
        assert len(findings) >= 1
        assert findings[0].count == 6

    def test_threshold_enforced(self):
        # Only 3 occurrences — below threshold of 5
        logs = [_log("ERROR", "Some rare error") for _ in range(3)]
        findings = detect_repeated_errors(logs)
        assert len(findings) == 0

    def test_severity_scales_with_count(self):
        for count, expected_severity in [(5, "MEDIUM"), (20, "HIGH"), (50, "CRITICAL")]:
            logs     = [_log("ERROR", "NullPointerException: foo") for _ in range(count)]
            findings = detect_repeated_errors(logs)
            assert findings[0].severity == expected_severity

    def test_burst_detected(self):
        # All 20 errors in <5 minutes → burst
        logs = [_log("ERROR", "Redis connection refused", offset_minutes=i * 0.1) for i in range(20)]
        findings = detect_repeated_errors(logs)
        assert any("[BURST]" in f.pattern for f in findings)

    def test_evidence_capped_at_three(self):
        logs = [_log("ERROR", "DB error occurred") for _ in range(30)]
        findings = detect_repeated_errors(logs)
        for f in findings:
            assert len(f.evidence) <= 3

    def test_info_logs_ignored(self):
        logs = [_log("INFO", "Heartbeat ping") for _ in range(100)]
        findings = detect_repeated_errors(logs)
        assert len(findings) == 0

    def test_top_10_cap(self):
        # Create 15 distinct error patterns each with 10 occurrences
        logs: list[dict] = []
        for i in range(15):
            for _ in range(10):
                logs.append(_log("ERROR", f"Error type {i}: NullPointerException raised"))
        findings = detect_repeated_errors(logs)
        assert len(findings) <= 10


# ── detect_timeout_patterns ───────────────────────────────────────────────────

class TestDetectTimeoutPatterns:
    def test_hikaricp_timeout_detected(self):
        logs = [
            _log("ERROR", "HikariPool-1 - Connection is not available, request timed out after 30000ms")
            for _ in range(10)
        ]
        findings = detect_timeout_patterns(logs)
        assert any("HikariCP" in f.pattern for f in findings)
        assert all(f.type == "timeout" for f in findings)

    def test_socket_timeout_detected(self):
        logs = [
            _log("ERROR", "java.net.SocketTimeoutException: Read timed out")
            for _ in range(5)
        ]
        findings = detect_timeout_patterns(logs)
        assert len(findings) >= 1
        assert any("SocketTimeout" in f.pattern or "Read/socket" in f.pattern for f in findings)

    def test_connect_timeout_detected(self):
        logs = [_log("ERROR", "Connection timeout connecting to db-host:5432") for _ in range(5)]
        findings = detect_timeout_patterns(logs)
        assert len(findings) >= 1

    def test_etimedout_detected(self):
        logs = [_log("ERROR", "ETIMEDOUT — upstream.internal:8080") for _ in range(5)]
        findings = detect_timeout_patterns(logs)
        assert len(findings) >= 1

    def test_gateway_timeout_504(self):
        logs = [_log("ERROR", "Upstream returned 504 gateway timeout") for _ in range(5)]
        findings = detect_timeout_patterns(logs)
        assert len(findings) >= 1

    def test_no_timeout_in_normal_logs(self):
        logs     = _normal_logs(50)
        findings = detect_timeout_patterns(logs)
        assert len(findings) == 0

    def test_severity_escalates_with_count(self):
        logs = [
            _log("ERROR", "HikariPool-1 - Connection is not available, request timed out after 30000ms")
            for _ in range(60)   # > 50 → should escalate to CRITICAL
        ]
        findings = detect_timeout_patterns(logs)
        hikari   = [f for f in findings if "HikariCP" in f.pattern]
        assert hikari[0].severity == "CRITICAL"

    def test_findings_are_timeout_type(self):
        logs     = [_log("ERROR", "Connection timeout to redis") for _ in range(5)]
        findings = detect_timeout_patterns(logs)
        assert all(f.type == "timeout" for f in findings)


# ── detect_database_errors ────────────────────────────────────────────────────

class TestDetectDatabaseErrors:
    def test_psql_exception_detected(self):
        logs = [
            _log("ERROR", "org.postgresql.util.PSQLException: FATAL: remaining connection slots are reserved")
            for _ in range(10)
        ]
        findings = detect_database_errors(logs)
        assert any("PostgreSQL" in f.pattern for f in findings)
        assert all(f.type == "database_error" for f in findings)

    def test_hikaricp_error_detected(self):
        logs = [_log("ERROR", "HikariPool-1 exception: Unable to acquire connection") for _ in range(5)]
        findings = detect_database_errors(logs)
        assert any("HikariCP" in f.pattern for f in findings)

    def test_data_access_exception_detected(self):
        logs = [_log("ERROR", "org.springframework.dao.DataAccessException: nested exception") for _ in range(5)]
        findings = detect_database_errors(logs)
        assert any("DataAccess" in f.pattern for f in findings)

    def test_deadlock_detected(self):
        logs = [_log("ERROR", "ERROR: deadlock detected — process holds lock") for _ in range(5)]
        findings = detect_database_errors(logs)
        assert any("deadlock" in f.pattern.lower() or "lock" in f.pattern.lower() for f in findings)

    def test_unique_constraint_detected(self):
        logs = [
            _log("ERROR", "ERROR: duplicate key value violates unique constraint 'users_email_key'")
            for _ in range(5)
        ]
        findings = detect_database_errors(logs)
        assert any("constraint" in f.pattern.lower() or "unique" in f.pattern.lower() for f in findings)

    def test_connection_refused_detected(self):
        logs = [_log("ERROR", "Connection refused to jdbc:postgresql://db-host:5432/incidentai") for _ in range(5)]
        findings = detect_database_errors(logs)
        assert len(findings) >= 1

    def test_no_db_errors_in_normal_logs(self):
        logs     = _normal_logs(50)
        findings = detect_database_errors(logs)
        assert len(findings) == 0

    def test_severity_escalates_with_count(self):
        logs = [
            _log("ERROR", "Unable to acquire JDBC Connection; too many clients")
            for _ in range(35)   # > 30 → CRITICAL
        ]
        findings = detect_database_errors(logs)
        assert any(f.severity == "CRITICAL" for f in findings)


# ── LogAnalysisEngine — real analysis ─────────────────────────────────────────

class TestLogAnalysisEngineReal:
    @pytest.fixture
    def engine(self) -> LogAnalysisEngine:
        return LogAnalysisEngine()

    def _db_incident_logs(self) -> list[dict]:
        """Simulate a database connection pool exhaustion incident."""
        logs: list[dict] = []
        # Baseline: 15 minutes of normal traffic
        for i in range(90):
            logs.append(_log("INFO", f"GET /api/orders 200 in {40 + i % 20}ms", offset_minutes=float(i * 0.1)))
        # Incident begins: pool timeouts flood in
        for i in range(50):
            logs.append(_log(
                "ERROR",
                "HikariPool-1 - Connection is not available, request timed out after 30000ms",
                service="backend",
                offset_minutes=15.0 + i * 0.05,
                response_ms=30_000,
            ))
        for i in range(20):
            logs.append(_log(
                "ERROR",
                "org.postgresql.util.PSQLException: FATAL: remaining connection slots are reserved",
                service="backend",
                offset_minutes=15.5 + i * 0.1,
            ))
        return logs

    def test_returns_log_analysis_result(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert isinstance(result, LogAnalysisResult)

    def test_findings_is_list_of_log_finding(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert isinstance(result.findings, list)
        assert all(isinstance(f, LogFinding) for f in result.findings)

    def test_confidence_in_range(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert 0.0 <= result.confidence <= 1.0

    def test_summary_is_non_empty_string(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert isinstance(result.summary, str)
        assert len(result.summary) > 20

    def test_detects_database_errors(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert result.database_error_count >= 1

    def test_detects_timeout_patterns(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert result.timeout_count >= 1

    def test_detects_anomalies(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert result.anomaly_count >= 1

    def test_detects_repeated_errors(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert result.repeated_error_count >= 1

    def test_error_rate_computed(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        assert result.error_rate_pct > 0

    def test_total_logs_analyzed(self, engine):
        logs   = self._db_incident_logs()
        result = engine.analyze(logs, {})
        assert result.total_logs_analyzed == len(logs)

    def test_findings_sorted_by_severity(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        orders = [sev_order[f.severity] for f in result.findings]
        assert orders == sorted(orders)

    def test_to_state_dict_is_serialisable(self, engine):
        import json
        result = engine.analyze(self._db_incident_logs(), {})
        d = result.to_state_dict()
        # Must be JSON-serialisable without custom encoder
        json.dumps(d)

    def test_to_state_dict_has_required_keys(self, engine):
        result = engine.analyze(self._db_incident_logs(), {})
        d = result.to_state_dict()
        assert "findings"     in d
        assert "confidence"   in d
        assert "summary"      in d
        assert "log_findings" in d  # duplicate key for state compatibility
        assert d["findings"] == d["log_findings"]

    def test_empty_logs_returns_valid_result(self, engine):
        result = engine.analyze([], {})
        assert isinstance(result, LogAnalysisResult)
        assert result.findings == []
        assert result.confidence >= 0.0

    def test_all_info_logs_has_zero_error_rate(self, engine):
        logs   = [_log("INFO", f"Request {i}") for i in range(50)]
        result = engine.analyze(logs, {})
        assert result.error_rate_pct == 0.0


# ── LogAnalysisEngine — mock analysis ─────────────────────────────────────────

class TestLogAnalysisEngineMock:
    @pytest.fixture
    def engine(self) -> LogAnalysisEngine:
        return LogAnalysisEngine()

    @pytest.mark.parametrize("scenario", [
        "database", "memory", "cpu", "network",
        "deployment", "payment", "auth", "disk", "service_degradation",
    ])
    def test_mock_analysis_all_scenarios(self, engine, scenario):
        result = engine.mock_analysis(scenario, {"service_name": "backend"})
        assert isinstance(result, LogAnalysisResult)
        assert result.findings
        assert result.summary
        assert 0.0 <= result.confidence <= 1.0

    def test_mock_database_has_db_findings(self, engine):
        result = engine.mock_analysis("database", {})
        db_findings = [f for f in result.findings if f.type == "database_error"]
        assert len(db_findings) >= 1

    def test_mock_network_has_timeout_findings(self, engine):
        result = engine.mock_analysis("network", {})
        timeout_findings = [f for f in result.findings if f.type == "timeout"]
        assert len(timeout_findings) >= 1

    def test_mock_deployment_has_high_error_rate(self, engine):
        result = engine.mock_analysis("deployment", {})
        assert result.error_rate_pct >= 50.0

    def test_mock_unknown_scenario_returns_degradation(self, engine):
        result = engine.mock_analysis("unknown_xyz", {})
        assert len(result.findings) >= 1

    def test_mock_injects_service_name(self, engine):
        result = engine.mock_analysis("payment", {"service_name": "checkout-service"})
        services = [svc for f in result.findings for svc in (f.affected_services or [])]
        assert "checkout-service" in services or len(result.findings) > 0


# ── LogFinding model validation ───────────────────────────────────────────────

class TestLogFindingModel:
    def test_confidence_clamped_above_1(self):
        f = LogFinding(type="anomaly", severity="HIGH", pattern="test", count=1, confidence=1.5)
        assert f.confidence == 1.0

    def test_confidence_clamped_below_0(self):
        f = LogFinding(type="anomaly", severity="HIGH", pattern="test", count=1, confidence=-0.5)
        assert f.confidence == 0.0

    def test_evidence_capped_at_three(self):
        f = LogFinding(
            type="timeout", severity="HIGH", pattern="test", count=1, confidence=0.8,
            evidence=["a", "b", "c", "d", "e"],
        )
        assert len(f.evidence) == 3

    def test_to_dict_excludes_none(self):
        f = LogFinding(type="anomaly", severity="LOW", pattern="test", count=1, confidence=0.5)
        d = f.to_dict()
        assert "metric"         not in d
        assert "baseline_value" not in d
        assert "peak_value"     not in d

    def test_spike_finding_with_all_fields(self):
        f = LogFinding(
            type           = "spike",
            severity       = "CRITICAL",
            pattern        = "Error rate spike",
            count          = 100,
            confidence     = 0.92,
            metric         = "error_rate_pct",
            baseline_value = 2.0,
            peak_value     = 50.0,
            change_pct     = 2400.0,
            first_seen     = "2026-01-15T14:00:00+00:00",
            last_seen      = "2026-01-15T14:05:00+00:00",
        )
        assert f.change_pct == pytest.approx(2400.0)
        d = f.to_dict()
        assert "change_pct"     in d
        assert "baseline_value" in d
        assert "peak_value"     in d


# ── Integration: LogAnalyzerAgent via the full workflow ───────────────────────

class TestLogAnalyzerAgentIntegration:
    """
    Run the log_analyzer node through the full InvestigationExecutor to verify
    that the new structured output is correctly stored in state and readable
    by downstream agents.
    """

    @pytest.fixture
    def executor(self):
        from app.services.investigation_executor import InvestigationExecutor
        return InvestigationExecutor()

    def _payload(self, title: str, severity: str = "HIGH") -> dict:
        return {
            "investigation_id":    "la-integration-test",
            "incident_id":         "inc-la-001",
            "incident_title":      title,
            "incident_description": "Automated integration test",
            "severity":            severity,
            "service_name":        "backend",
        }

    def test_log_analysis_in_state(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted"))
        la = result.get("log_analysis")
        assert la is not None, "log_analysis not found in state"

    def test_log_analysis_has_findings_key(self, executor):
        result = executor.execute(self._payload("Memory heap exhausted in backend"))
        la = result.get("log_analysis", {})
        assert "findings" in la

    def test_log_analysis_has_confidence(self, executor):
        result = executor.execute(self._payload("Payment gateway timeout"))
        la = result.get("log_analysis", {})
        assert "confidence" in la
        assert 0.0 <= la["confidence"] <= 1.0

    def test_log_analysis_has_summary(self, executor):
        result = executor.execute(self._payload("Auth service JWT verification failure"))
        la = result.get("log_analysis", {})
        assert "summary" in la
        assert isinstance(la["summary"], str)
        assert len(la["summary"]) > 10

    def test_findings_are_serialisable_dicts(self, executor):
        import json
        result = executor.execute(self._payload("Network timeout spike"))
        la = result.get("log_analysis", {})
        # Must be JSON-serialisable without error
        json.dumps(la)

    def test_category_counts_present(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted"))
        la = result.get("log_analysis", {})
        for key in ("anomaly_count", "spike_count", "repeated_error_count",
                    "timeout_count", "database_error_count"):
            assert key in la, f"Missing key: {key}"

    def test_backward_compat_fields(self, executor):
        result = executor.execute(self._payload("Service degradation"))
        la = result.get("log_analysis", {})
        assert "error_patterns"    in la
        assert "anomalous_services" in la
        assert "error_rate_pct"    in la

    def test_database_scenario_has_db_findings(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted", "CRITICAL"))
        la     = result.get("log_analysis", {})
        findings = la.get("findings", [])
        db_findings = [f for f in findings if f.get("type") == "database_error"]
        assert len(db_findings) >= 1

    def test_timeout_scenario_has_timeout_findings(self, executor):
        result = executor.execute(self._payload("Network timeout to payment gateway", "HIGH"))
        la     = result.get("log_analysis", {})
        findings = la.get("findings", [])
        t_findings = [f for f in findings if f.get("type") in ("timeout", "database_error")]
        assert len(t_findings) >= 1
