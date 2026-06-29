"""
Log Analysis Engine
───────────────────
Orchestrates all five detectors and computes the final ``LogAnalysisResult``.

Two execution paths:
  ``analyze(logs, incident)``   — runs real detectors on actual log entries.
  ``mock_analysis(scenario, incident)`` — returns scenario-aware mock findings
                                          when no real logs are available.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from app.agents.log_analysis.detectors import (
    LogStats,
    compute_stats,
    detect_anomalies,
    detect_database_errors,
    detect_repeated_errors,
    detect_spikes,
    detect_timeout_patterns,
)
from app.agents.log_analysis.types import LogAnalysisResult, LogFinding

# ── mock data (one rich finding set per incident scenario) ────────────────────

_MOCK_FINDINGS: dict[str, list[dict[str, Any]]] = {
    "database": [
        {
            "type": "database_error", "severity": "CRITICAL",
            "pattern": "HikariCP pool error: 47 occurrence(s)",
            "count": 47, "confidence": 0.95,
            "evidence": [
                "HikariPool-1 - Connection is not available, request timed out after 30000ms",
                "Unable to acquire JDBC Connection; nested exception is org.hibernate.exception",
            ],
            "affected_services": ["backend", "payment-service"],
        },
        {
            "type": "database_error", "severity": "CRITICAL",
            "pattern": "PostgreSQL error: remaining connection slots are reserved — 23 occurrence(s)",
            "count": 23, "confidence": 0.93,
            "evidence": [
                "org.postgresql.util.PSQLException: FATAL: remaining connection slots are reserved",
                "FATAL: sorry, too many clients already",
            ],
            "affected_services": ["backend"],
        },
        {
            "type": "timeout", "severity": "CRITICAL",
            "pattern": "HikariCP connection pool timeout: 47 occurrence(s)",
            "count": 47, "confidence": 0.95,
            "evidence": [
                "HikariPool-1 - Connection is not available, request timed out after 30000ms",
            ],
            "affected_services": ["backend", "order-service"],
        },
        {
            "type": "repeated_error", "severity": "CRITICAL",
            "pattern": '"Unable to acquire JDBC Connection" repeated 47× (burst: all within 4.2 min)',
            "count": 47, "confidence": 0.94,
            "evidence": ["Unable to acquire JDBC Connection; nested exception is org.hibernate"],
            "affected_services": ["backend"],
        },
        {
            "type": "anomaly", "severity": "HIGH",
            "pattern": "Elevated error rate: 38.4% of 1,240 log entries are ERROR/FATAL",
            "count": 476, "confidence": 0.91,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 38.4, "change_pct": 3_740.0,
            "affected_services": ["backend", "payment-service", "order-service"],
        },
        {
            "type": "spike", "severity": "HIGH",
            "pattern": "Error-rate spike in 5-min window starting 14:22 UTC: 73.1% vs. median 4.2%",
            "count": 183, "confidence": 0.87,
            "metric": "error_rate_pct", "baseline_value": 4.2, "peak_value": 73.1, "change_pct": 1_640.5,
        },
    ],
    "memory": [
        {
            "type": "anomaly", "severity": "CRITICAL",
            "pattern": "Novel error class appeared suddenly: OutOfMemoryError (34 occurrences, absent in earlier logs)",
            "count": 34, "confidence": 0.92,
            "affected_services": ["backend"],
        },
        {
            "type": "repeated_error", "severity": "CRITICAL",
            "pattern": '"java.lang.OutOfMemoryError: Java heap space" repeated 34×',
            "count": 34, "confidence": 0.95,
            "evidence": ["java.lang.OutOfMemoryError: Java heap space"],
            "affected_services": ["backend"],
        },
        {
            "type": "spike", "severity": "HIGH",
            "pattern": "Error-rate spike at 09:47 UTC: 56.3% vs. median 2.1%",
            "count": 56, "confidence": 0.83,
            "metric": "error_rate_pct", "baseline_value": 2.1, "peak_value": 56.3, "change_pct": 2_581.0,
        },
        {
            "type": "anomaly", "severity": "HIGH",
            "pattern": "Elevated error rate: 21.7% of 840 log entries are ERROR/FATAL",
            "count": 182, "confidence": 0.87,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 21.7, "change_pct": 2_070.0,
        },
    ],
    "cpu": [
        {
            "type": "repeated_error", "severity": "HIGH",
            "pattern": '"Task rejected from ThreadPoolExecutor" repeated 28×',
            "count": 28, "confidence": 0.88,
            "evidence": ["Task rejected from java.util.concurrent.ThreadPoolExecutor[Running, pool size = 200]"],
            "affected_services": ["backend", "compute-service"],
        },
        {
            "type": "anomaly", "severity": "HIGH",
            "pattern": "Elevated error rate: 14.2% of 620 log entries are ERROR/FATAL",
            "count": 88, "confidence": 0.85,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 14.2, "change_pct": 1_320.0,
        },
        {
            "type": "spike", "severity": "HIGH",
            "pattern": "Log-volume spike: 480 entries in 5 min vs. median 80",
            "count": 480, "confidence": 0.77,
            "metric": "log_volume", "baseline_value": 80.0, "peak_value": 480.0, "change_pct": 500.0,
        },
        {
            "type": "timeout", "severity": "HIGH",
            "pattern": "Request timeout: 17 occurrence(s)",
            "count": 17, "confidence": 0.82,
            "evidence": ["Request queue full (size=1000), rejecting new requests"],
        },
    ],
    "network": [
        {
            "type": "timeout", "severity": "CRITICAL",
            "pattern": "Read/socket timeout: 89 occurrence(s)",
            "count": 89, "confidence": 0.96,
            "evidence": [
                "java.net.SocketTimeoutException: Read timed out",
                "io.netty.channel.ConnectTimeoutException: connection timed out",
            ],
            "affected_services": ["api-gateway", "backend", "payment-service"],
        },
        {
            "type": "timeout", "severity": "HIGH",
            "pattern": "Network-level timeout (ETIMEDOUT/ECONNRESET): 42 occurrence(s)",
            "count": 42, "confidence": 0.90,
            "evidence": ["Connection reset by peer", "ECONNRESET"],
        },
        {
            "type": "spike", "severity": "CRITICAL",
            "pattern": "Response-time spike: 241 requests exceeded 9,800ms threshold (baseline: 35ms, peak: 29,400ms)",
            "count": 241, "confidence": 0.89,
            "metric": "response_time_ms", "baseline_value": 35.0, "peak_value": 29_400.0, "change_pct": 83_914.3,
        },
        {
            "type": "anomaly", "severity": "HIGH",
            "pattern": "Elevated error rate: 29.5% of 1,480 log entries are ERROR/FATAL",
            "count": 437, "confidence": 0.90,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 29.5, "change_pct": 2_850.0,
        },
    ],
    "deployment": [
        {
            "type": "anomaly", "severity": "CRITICAL",
            "pattern": "Elevated error rate: 55.0% of 320 log entries are ERROR/FATAL",
            "count": 176, "confidence": 0.95,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 55.0, "change_pct": 5_400.0,
        },
        {
            "type": "repeated_error", "severity": "CRITICAL",
            "pattern": '"BeanCreationException: Error creating bean" repeated 22×',
            "count": 22, "confidence": 0.94,
            "evidence": ["BeanCreationException: Error creating bean with name 'dataSource'"],
            "affected_services": ["backend"],
        },
        {
            "type": "anomaly", "severity": "CRITICAL",
            "pattern": "Novel error class appeared suddenly: NoSuchMethodError (22 occurrences, absent in earlier logs)",
            "count": 22, "confidence": 0.93,
        },
        {
            "type": "spike", "severity": "CRITICAL",
            "pattern": "Error-rate spike coincides with deploy window: 55.0% vs. median 1.1%",
            "count": 176, "confidence": 0.95,
            "metric": "error_rate_pct", "baseline_value": 1.1, "peak_value": 55.0, "change_pct": 4_900.0,
        },
    ],
    "payment": [
        {
            "type": "timeout", "severity": "CRITICAL",
            "pattern": "Connection timeout (gateway): 54 occurrence(s)",
            "count": 54, "confidence": 0.94,
            "evidence": [
                "Payment gateway timeout after 15s: stripe.com",
                "HttpClient read timeout after 15000ms connecting to payment-gateway.internal",
            ],
            "affected_services": ["payment-service", "fraud-service"],
        },
        {
            "type": "repeated_error", "severity": "HIGH",
            "pattern": '"Transaction declined: downstream processor unavailable" repeated 41×',
            "count": 41, "confidence": 0.90,
            "evidence": ["Transaction declined: downstream processor unavailable"],
            "affected_services": ["payment-service"],
        },
        {
            "type": "anomaly", "severity": "HIGH",
            "pattern": "Elevated error rate: 18.6% of 920 log entries are ERROR/FATAL",
            "count": 171, "confidence": 0.87,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 18.6, "change_pct": 1_760.0,
        },
        {
            "type": "spike", "severity": "HIGH",
            "pattern": "Response-time spike: 54 requests exceeded 15,000ms (baseline: 210ms, peak: 31,200ms)",
            "count": 54, "confidence": 0.88,
            "metric": "response_time_ms", "baseline_value": 210.0, "peak_value": 31_200.0, "change_pct": 14_757.1,
        },
    ],
    "auth": [
        {
            "type": "anomaly", "severity": "CRITICAL",
            "pattern": "Elevated error rate: 45.3% of 480 log entries are ERROR/FATAL",
            "count": 217, "confidence": 0.93,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 45.3, "change_pct": 4_430.0,
        },
        {
            "type": "repeated_error", "severity": "CRITICAL",
            "pattern": '"JWT signature verification failed" repeated 217×',
            "count": 217, "confidence": 0.96,
            "evidence": ["JWT signature verification failed for token issued by auth-service"],
            "affected_services": ["auth-service", "api-gateway"],
        },
        {
            "type": "database_error", "severity": "HIGH",
            "pattern": "JDBC connection refused/reset: 38 occurrence(s)",
            "count": 38, "confidence": 0.88,
            "evidence": ["Redis connection refused — cannot validate session"],
            "affected_services": ["auth-service"],
        },
    ],
    "disk": [
        {
            "type": "anomaly", "severity": "CRITICAL",
            "pattern": "Elevated error rate: 62.1% of 540 log entries are ERROR/FATAL",
            "count": 335, "confidence": 0.96,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 62.1, "change_pct": 6_110.0,
        },
        {
            "type": "repeated_error", "severity": "CRITICAL",
            "pattern": '"java.io.IOException: No space left on device" repeated 335×',
            "count": 335, "confidence": 0.97,
            "evidence": ["java.io.IOException: No space left on device"],
            "affected_services": ["backend", "database"],
        },
        {
            "type": "spike", "severity": "CRITICAL",
            "pattern": "Log-volume spike: all errors concentrated in final 5-min window",
            "count": 335, "confidence": 0.89,
            "metric": "log_volume",
        },
    ],
    "service_degradation": [
        {
            "type": "anomaly", "severity": "HIGH",
            "pattern": "Elevated error rate: 12.3% of 1,120 log entries are ERROR/FATAL",
            "count": 138, "confidence": 0.83,
            "metric": "error_rate_pct", "baseline_value": 1.0, "peak_value": 12.3, "change_pct": 1_130.0,
        },
        {
            "type": "timeout", "severity": "HIGH",
            "pattern": "Connection timeout: 22 occurrence(s)",
            "count": 22, "confidence": 0.82,
            "evidence": ["Upstream service returned 503 Service Unavailable"],
            "affected_services": ["api-gateway", "backend"],
        },
        {
            "type": "repeated_error", "severity": "HIGH",
            "pattern": '"Circuit breaker OPEN for downstream-api" repeated 14×',
            "count": 14, "confidence": 0.86,
            "evidence": ["Circuit breaker OPEN for downstream-api — fast-failing requests"],
            "affected_services": ["api-gateway"],
        },
        {
            "type": "spike", "severity": "MEDIUM",
            "pattern": "Error-rate spike: 38.2% vs. median 3.1% in worst 5-min window",
            "count": 43, "confidence": 0.80,
            "metric": "error_rate_pct", "baseline_value": 3.1, "peak_value": 38.2, "change_pct": 1_132.3,
        },
    ],
}

_MOCK_STATS: dict[str, dict[str, Any]] = {
    "database":          {"error_rate_pct": 38.4, "total_logs": 1_240, "first_error": "T-22 min"},
    "memory":            {"error_rate_pct": 21.7, "total_logs":   840, "first_error": "T-35 min"},
    "cpu":               {"error_rate_pct": 14.2, "total_logs":   620, "first_error": "T-18 min"},
    "network":           {"error_rate_pct": 29.5, "total_logs": 1_480, "first_error": "T-28 min"},
    "deployment":        {"error_rate_pct": 55.0, "total_logs":   320, "first_error": "T-5 min"},
    "payment":           {"error_rate_pct": 18.6, "total_logs":   920, "first_error": "T-41 min"},
    "auth":              {"error_rate_pct": 45.3, "total_logs":   480, "first_error": "T-12 min"},
    "disk":              {"error_rate_pct": 62.1, "total_logs":   540, "first_error": "T-55 min"},
    "service_degradation":{"error_rate_pct":12.3, "total_logs": 1_120, "first_error": "T-30 min"},
}


class LogAnalysisEngine:
    """
    Orchestrates all five log analysis detectors and produces a structured
    ``LogAnalysisResult``.

    Usage::

        engine = LogAnalysisEngine()

        # With real logs from the backend:
        result = engine.analyze(logs, incident_dict)

        # Without real logs (backend unreachable):
        result = engine.mock_analysis("database", incident_dict)
    """

    # ── real analysis ─────────────────────────────────────────────────────────

    def analyze(
        self,
        logs: list[dict[str, Any]],
        incident: dict[str, Any],
    ) -> LogAnalysisResult:
        """
        Run all five detectors on actual log entries.
        Returns a fully populated ``LogAnalysisResult``.
        """
        stats = compute_stats(logs)

        # Run all detectors
        anomalies   = detect_anomalies(logs, stats)
        spikes      = detect_spikes(logs, stats)
        repeated    = detect_repeated_errors(logs)
        timeouts    = detect_timeout_patterns(logs)
        db_errors   = detect_database_errors(logs)

        all_findings: list[LogFinding] = [
            *anomalies, *spikes, *repeated, *timeouts, *db_errors,
        ]

        # Sort by severity then count
        _sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        all_findings.sort(key=lambda f: (_sev_order.get(f.severity, 9), -f.count))

        # Aggregate statistics for backward-compat fields
        error_patterns = list(dict.fromkeys(
            f.pattern for f in (repeated + timeouts + db_errors)
        ))[:8]
        top_errors = list(dict.fromkeys(
            _extract_exception(f.pattern) for f in repeated
            if _extract_exception(f.pattern)
        ))[:5]
        anomalous_services = _unique_services(all_findings)

        first_error_at = (
            stats.first_ts.isoformat() if stats.first_ts else None
        )

        confidence = self._compute_confidence(all_findings, stats, real_logs=True)

        summary = self._build_summary(
            all_findings, stats,
            anomalies, spikes, repeated, timeouts, db_errors,
        )

        return LogAnalysisResult(
            findings              = all_findings,
            confidence            = confidence,
            summary               = summary,
            anomaly_count         = len(anomalies),
            spike_count           = len(spikes),
            repeated_error_count  = len(repeated),
            timeout_count         = len(timeouts),
            database_error_count  = len(db_errors),
            total_logs_analyzed   = stats.total,
            error_rate_pct        = stats.error_rate_pct,
            warning_rate_pct      = stats.warning_rate_pct,
            unique_services       = stats.unique_services,
            anomalous_services    = anomalous_services,
            error_patterns        = error_patterns,
            top_errors            = top_errors,
            first_error_at        = first_error_at,
            last_error_at         = stats.last_ts.isoformat() if stats.last_ts else None,
        )

    # ── mock analysis (no real logs) ──────────────────────────────────────────

    def mock_analysis(
        self,
        scenario: str,
        incident: dict[str, Any],
    ) -> LogAnalysisResult:
        """
        Return scenario-aware mock findings when no real logs are available.
        Findings are pre-defined per incident scenario type.
        """
        raw_findings = _MOCK_FINDINGS.get(scenario, _MOCK_FINDINGS["service_degradation"])
        mock_stats   = _MOCK_STATS.get(scenario, _MOCK_STATS["service_degradation"])
        service_name = incident.get("service_name") or incident.get("serviceName", "")

        findings: list[LogFinding] = []
        for f_dict in raw_findings:
            d = dict(f_dict)
            # Inject real service name if present
            if service_name and not d.get("affected_services"):
                d["affected_services"] = [service_name]
            findings.append(LogFinding(**d))

        # Category counts
        type_counts: dict[str, int] = {
            "anomaly": 0, "spike": 0,
            "repeated_error": 0, "timeout": 0, "database_error": 0,
        }
        for f in findings:
            type_counts[f.type] = type_counts.get(f.type, 0) + 1

        error_rate   = mock_stats["error_rate_pct"]
        total_logs   = mock_stats["total_logs"]
        first_error  = mock_stats["first_error"]
        confidence   = self._compute_confidence(findings, None, real_logs=False)

        summary = self._build_summary_from_counts(
            findings, error_rate, total_logs, first_error, type_counts
        )

        return LogAnalysisResult(
            findings              = findings,
            confidence            = confidence,
            summary               = summary,
            anomaly_count         = type_counts["anomaly"],
            spike_count           = type_counts["spike"],
            repeated_error_count  = type_counts["repeated_error"],
            timeout_count         = type_counts["timeout"],
            database_error_count  = type_counts["database_error"],
            total_logs_analyzed   = total_logs,
            error_rate_pct        = error_rate,
            unique_services       = [service_name] if service_name else [],
            anomalous_services    = _unique_services(findings),
            error_patterns        = [f.pattern for f in findings if f.type == "repeated_error"][:5],
            top_errors            = [],
            first_error_at        = None,
        )

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _compute_confidence(
        findings: list[LogFinding],
        stats: LogStats | None,
        real_logs: bool,
    ) -> float:
        base = 0.85 if real_logs else 0.70
        # Each detector category that found something adds 0.03
        detected = {f.type for f in findings}
        base += len(detected) * 0.03
        # Boost for high-severity findings
        crit_count = sum(1 for f in findings if f.severity == "CRITICAL")
        base += min(crit_count * 0.02, 0.08)
        # Boost for large real log sample
        if stats and stats.total >= 100:
            base += 0.03
        return round(min(base, 0.97), 3)

    @staticmethod
    def _build_summary(
        all_findings: list[LogFinding],
        stats: LogStats,
        anomalies: list[LogFinding],
        spikes: list[LogFinding],
        repeated: list[LogFinding],
        timeouts: list[LogFinding],
        db_errors: list[LogFinding],
    ) -> str:
        parts: list[str] = []
        total = stats.total

        if stats.error_rate_pct >= 3:
            parts.append(
                f"Error rate: {stats.error_rate_pct:.1f}% of {total:,} log entries"
            )
        if db_errors:
            top = db_errors[0]
            parts.append(f"DB errors: {top.pattern} (×{top.count})")
        if timeouts:
            top = timeouts[0]
            parts.append(f"Timeouts: {top.pattern}")
        if repeated:
            top = repeated[0]
            parts.append(f"Repeated: {top.count}× '{top.pattern[:80]}'")
        if spikes:
            top = spikes[0]
            parts.append(f"Spike detected ({top.metric or 'error_rate'})")

        if not parts:
            return f"Log analysis completed. {total:,} entries examined, no significant issues found."

        crit = sum(1 for f in all_findings if f.severity == "CRITICAL")
        high = sum(1 for f in all_findings if f.severity == "HIGH")
        prefix = (
            f"Found {len(all_findings)} finding(s) "
            f"({crit} CRITICAL, {high} HIGH) across {total:,} log entries. "
        )
        return prefix + "; ".join(parts[:4]) + "."

    @staticmethod
    def _build_summary_from_counts(
        findings: list[LogFinding],
        error_rate: float,
        total_logs: int,
        first_error: str,
        type_counts: dict[str, int],
    ) -> str:
        crit = sum(1 for f in findings if f.severity == "CRITICAL")
        high = sum(1 for f in findings if f.severity == "HIGH")
        parts = [
            f"Found {len(findings)} finding(s) ({crit} CRITICAL, {high} HIGH)",
            f"error rate {error_rate:.1f}% across {total_logs:,} logs",
            f"first anomaly: {first_error}",
        ]
        for t in ("database_error", "timeout", "repeated_error"):
            if type_counts.get(t, 0):
                parts.append(f"{type_counts[t]} {t.replace('_',' ')} finding(s)")
        return "; ".join(parts) + "."


# ── internal helpers ──────────────────────────────────────────────────────────

def _unique_services(findings: list[LogFinding]) -> list[str]:
    seen: dict[str, None] = {}
    for f in findings:
        for svc in (f.affected_services or []):
            seen[svc] = None
    return list(seen)[:8]


def _extract_exception(pattern: str) -> str:
    """Pull the first *Exception / *Error token from a pattern string."""
    for token in pattern.split():
        t = token.rstrip(":,\"'")
        if t.endswith(("Exception", "Error", "Failure")):
            return t
    return ""
