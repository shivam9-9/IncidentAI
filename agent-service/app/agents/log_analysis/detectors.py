"""
Log Analysis Detectors
──────────────────────
Five pure functions, each accepting a list of log-entry dicts and returning
a list of ``LogFinding`` objects:

  detect_anomalies        — statistical deviations from normal patterns
  detect_spikes           — temporal surges in error rate / response time
  detect_repeated_errors  — high-frequency identical/similar messages
  detect_timeout_patterns — timeout-related log signatures
  detect_database_errors  — DB / connection-pool error signatures

Log entry dict schema (from the backend API):
  timestamp      : ISO-8601 string (may be absent / null)
  level          : INFO | DEBUG | WARN | WARNING | ERROR | FATAL | CRITICAL
  message        : str
  serviceName    : str
  traceId        : str | null
  requestId      : str | null
  rawLine        : str | null
  httpMethod     : str | null
  httpPath       : str | null
  httpStatus     : int | null
  responseTimeMs : int | null

All detectors are pure functions — no I/O, no external calls.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agents.log_analysis.types import LogFinding, Severity

# ── helpers ───────────────────────────────────────────────────────────────────

_ERROR_LEVELS   = frozenset({"ERROR", "FATAL", "CRITICAL"})
_WARNING_LEVELS = frozenset({"WARN", "WARNING"})

_UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I
)
_IP_RE   = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}")
_HEX_RE  = re.compile(r"0x[0-9a-f]+", re.I)
_NUM_RE  = re.compile(r"\d+(?:\.\d+)?")   # no word-boundary: catches "30000ms", "100ms", etc.
_WS_RE   = re.compile(r"\s+")


def _level(entry: dict[str, Any]) -> str:
    return (entry.get("level") or "").upper()


def _msg(entry: dict[str, Any]) -> str:
    return entry.get("message") or entry.get("rawLine") or ""


def _svc(entry: dict[str, Any]) -> str:
    return entry.get("serviceName") or ""


def _ts(entry: dict[str, Any]) -> datetime | None:
    raw = entry.get("timestamp") or ""
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _normalize_msg(msg: str) -> str:
    """Remove volatile tokens so similar messages collapse to the same key."""
    msg = _UUID_RE.sub("<uuid>", msg)
    msg = _IP_RE.sub("<ip>", msg)
    msg = _HEX_RE.sub("<hex>", msg)
    msg = _NUM_RE.sub("<n>", msg)
    msg = _WS_RE.sub(" ", msg)
    return msg.strip().lower()[:300]


def _severity_from_rate(rate_pct: float) -> Severity:
    if rate_pct >= 25:  return "CRITICAL"
    if rate_pct >= 10:  return "HIGH"
    if rate_pct >= 3:   return "MEDIUM"
    return "LOW"


def _severity_from_count(count: int) -> Severity:
    if count >= 50: return "CRITICAL"
    if count >= 20: return "HIGH"
    if count >= 5:  return "MEDIUM"
    return "LOW"


# ── log stats (computed once, shared across detectors) ────────────────────────

@dataclass
class LogStats:
    total:            int
    error_count:      int
    warn_count:       int
    error_rate_pct:   float
    warning_rate_pct: float
    unique_services:  list[str]
    timestamps:       list[datetime]   # sorted
    first_ts:         datetime | None
    last_ts:          datetime | None
    time_range_min:   float            # span in minutes (0 if no timestamps)
    has_response_times: bool


def compute_stats(logs: list[dict[str, Any]]) -> LogStats:
    """Single pass over all log entries to compute shared statistics."""
    error_count = warn_count = 0
    services: set[str] = set()
    timestamps: list[datetime] = []
    has_rt = False

    for entry in logs:
        lvl = _level(entry)
        if lvl in _ERROR_LEVELS:
            error_count += 1
        elif lvl in _WARNING_LEVELS:
            warn_count += 1
        svc = _svc(entry)
        if svc:
            services.add(svc)
        ts = _ts(entry)
        if ts is not None:
            timestamps.append(ts)
        if entry.get("responseTimeMs") is not None:
            has_rt = True

    total = len(logs)
    timestamps.sort()
    first_ts = timestamps[0]  if timestamps else None
    last_ts  = timestamps[-1] if timestamps else None
    time_range_min = (last_ts - first_ts).total_seconds() / 60 if first_ts and last_ts else 0.0

    return LogStats(
        total            = total,
        error_count      = error_count,
        warn_count       = warn_count,
        error_rate_pct   = round(error_count / max(total, 1) * 100, 2),
        warning_rate_pct = round(warn_count  / max(total, 1) * 100, 2),
        unique_services  = sorted(services),
        timestamps       = timestamps,
        first_ts         = first_ts,
        last_ts          = last_ts,
        time_range_min   = time_range_min,
        has_response_times = has_rt,
    )


# ── time-window binning (used by spike detector) ──────────────────────────────

@dataclass
class TimeWindow:
    window_start: datetime
    entries:      list[dict[str, Any]] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.entries)

    @property
    def errors(self) -> int:
        return sum(1 for e in self.entries if _level(e) in _ERROR_LEVELS)

    @property
    def error_rate(self) -> float:
        return self.errors / max(self.total, 1) * 100


def _bin_by_time(logs: list[dict[str, Any]], window_min: int = 5) -> list[TimeWindow]:
    """Group timestamped log entries into fixed-duration windows."""
    parsed: list[tuple[datetime, dict]] = []
    for entry in logs:
        ts = _ts(entry)
        if ts is not None:
            parsed.append((ts, entry))
    if not parsed:
        return []

    parsed.sort(key=lambda x: x[0])
    origin  = parsed[0][0]
    windows: dict[int, TimeWindow] = {}
    window_td = timedelta(minutes=window_min)

    for ts, entry in parsed:
        idx = int((ts - origin).total_seconds() / window_td.total_seconds())
        if idx not in windows:
            windows[idx] = TimeWindow(window_start=origin + idx * window_td)
        windows[idx].entries.append(entry)

    return [windows[k] for k in sorted(windows)]


# ─────────────────────────────────────────────────────────────────────────────
# Detector 1 — Anomalies
# ─────────────────────────────────────────────────────────────────────────────

def detect_anomalies(
    logs: list[dict[str, Any]],
    stats: LogStats,
) -> list[LogFinding]:
    """
    Detect statistical anomalies:
    • Critically / highly elevated error rate
    • Single-service error concentration (one service dominates errors)
    • Novel error class — exception type that appears only late in the log stream
    • HTTP 5xx rate anomaly (from httpStatus field)
    """
    findings: list[LogFinding] = []
    if not logs:
        return findings

    # ── 1a. Elevated overall error rate ───────────────────────────────────────
    if stats.error_rate_pct >= 3.0:
        errors = [e for e in logs if _level(e) in _ERROR_LEVELS]
        evidence = [_msg(e)[:200] for e in errors[:3]]
        findings.append(LogFinding(
            type              = "anomaly",
            severity          = _severity_from_rate(stats.error_rate_pct),
            pattern           = (
                f"Elevated error rate: {stats.error_rate_pct:.1f}% of "
                f"{stats.total:,} log entries are ERROR/FATAL"
            ),
            count             = stats.error_count,
            confidence        = min(0.70 + stats.error_rate_pct / 100, 0.97),
            evidence          = evidence,
            affected_services = stats.unique_services[:5],
            first_seen        = stats.first_ts.isoformat() if stats.first_ts else None,
            last_seen         = stats.last_ts.isoformat()  if stats.last_ts  else None,
            metric            = "error_rate_pct",
            baseline_value    = 1.0,
            peak_value        = stats.error_rate_pct,
            change_pct        = round((stats.error_rate_pct - 1.0) / 1.0 * 100, 1),
        ))

    # ── 1b. Single-service error concentration ────────────────────────────────
    if stats.error_count >= 5 and len(stats.unique_services) > 1:
        svc_errors: Counter[str] = Counter()
        for e in logs:
            if _level(e) in _ERROR_LEVELS:
                svc_errors[_svc(e) or "unknown"] += 1
        if svc_errors:
            top_svc, top_count = svc_errors.most_common(1)[0]
            concentration = top_count / stats.error_count
            if concentration >= 0.65:
                findings.append(LogFinding(
                    type              = "anomaly",
                    severity          = "HIGH" if concentration >= 0.80 else "MEDIUM",
                    pattern           = (
                        f"Service '{top_svc}' accounts for "
                        f"{concentration:.0%} of all errors ({top_count} of {stats.error_count})"
                    ),
                    count             = top_count,
                    confidence        = 0.88,
                    affected_services = [top_svc],
                ))

    # ── 1c. Novel error class (appears only in last 25 % of log stream) ───────
    cutoff_idx = max(0, len(logs) - len(logs) // 4)
    early_exc: set[str] = set()
    late_exc:  Counter[str] = Counter()
    for i, entry in enumerate(logs):
        if _level(entry) not in _ERROR_LEVELS:
            continue
        for token in _msg(entry).split():
            token = token.rstrip(":,")
            if token.endswith(("Exception", "Error", "Failure")):
                if i < cutoff_idx:
                    early_exc.add(token)
                else:
                    late_exc[token] += 1

    novel = {t: c for t, c in late_exc.items() if t not in early_exc and c >= 3}
    if novel:
        top_novel = sorted(novel.items(), key=lambda x: -x[1])
        pattern_names = ", ".join(t for t, _ in top_novel[:3])
        total_novel   = sum(c for _, c in top_novel[:3])
        findings.append(LogFinding(
            type       = "anomaly",
            severity   = "HIGH",
            pattern    = (
                f"Novel error class(es) appeared suddenly: {pattern_names} "
                f"({total_novel} occurrences, absent in earlier logs)"
            ),
            count      = total_novel,
            confidence = 0.82,
        ))

    # ── 1d. HTTP 5xx anomaly ──────────────────────────────────────────────────
    http_entries = [e for e in logs if e.get("httpStatus") is not None]
    if http_entries:
        five_xx = [e for e in http_entries if (e.get("httpStatus") or 0) >= 500]
        five_xx_rate = len(five_xx) / len(http_entries) * 100
        if five_xx_rate >= 5.0:
            evidence = [
                f"{e.get('httpMethod','?')} {e.get('httpPath','?')} → {e.get('httpStatus')}"
                for e in five_xx[:3]
            ]
            findings.append(LogFinding(
                type           = "anomaly",
                severity       = _severity_from_rate(five_xx_rate),
                pattern        = (
                    f"HTTP 5xx error rate: {five_xx_rate:.1f}% "
                    f"({len(five_xx)} of {len(http_entries)} HTTP requests)"
                ),
                count          = len(five_xx),
                confidence     = 0.90,
                evidence       = evidence,
                metric         = "http_5xx_rate_pct",
                baseline_value = 1.0,
                peak_value     = five_xx_rate,
                change_pct     = round((five_xx_rate - 1.0) / 1.0 * 100, 1),
            ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 2 — Spikes
# ─────────────────────────────────────────────────────────────────────────────

def detect_spikes(
    logs: list[dict[str, Any]],
    stats: LogStats,
) -> list[LogFinding]:
    """
    Detect temporal surges:
    • Error-rate spike in a 5-minute window vs. median across all windows
    • Response-time spike (P95 vs. P50) from responseTimeMs field
    • Log-volume spike (sudden burst of messages)
    """
    findings: list[LogFinding] = []
    if not logs:
        return findings

    windows = _bin_by_time(logs, window_min=5)

    # ── 2a. Error-rate spike per time window ──────────────────────────────────
    if len(windows) >= 3:
        rates = [w.error_rate for w in windows]
        median_rate = statistics.median(rates)

        for w in windows:
            # Spike = window rate > 3× median AND at least 5 errors AND > 10%
            if (
                w.errors >= 5
                and w.error_rate > max(3 * median_rate, 15.0)
                and median_rate < w.error_rate
            ):
                change = (
                    round((w.error_rate - median_rate) / max(median_rate, 0.1) * 100, 1)
                    if median_rate > 0
                    else None
                )
                evidence = [_msg(e)[:200] for e in w.entries if _level(e) in _ERROR_LEVELS][:3]
                findings.append(LogFinding(
                    type           = "spike",
                    severity       = "CRITICAL" if w.error_rate >= 50 else "HIGH",
                    pattern        = (
                        f"Error-rate spike in 5-min window starting "
                        f"{w.window_start.strftime('%H:%M UTC')}: "
                        f"{w.error_rate:.1f}% vs. median {median_rate:.1f}%"
                    ),
                    count          = w.errors,
                    confidence     = 0.87,
                    evidence       = evidence,
                    first_seen     = w.window_start.isoformat(),
                    metric         = "error_rate_pct",
                    baseline_value = round(median_rate, 2),
                    peak_value     = round(w.error_rate, 2),
                    change_pct     = change,
                ))

    # ── 2b. Response-time spike ───────────────────────────────────────────────
    rt_pairs: list[tuple[float, dict]] = [
        (float(e["responseTimeMs"]), e)
        for e in logs
        if e.get("responseTimeMs") is not None
    ]
    if len(rt_pairs) >= 10:
        rt_values = [v for v, _ in rt_pairs]
        mean_rt = statistics.mean(rt_values)
        stdev_rt = statistics.pstdev(rt_values)
        threshold = mean_rt + 2.0 * stdev_rt  # > mean + 2σ

        spike_entries = [(v, e) for v, e in rt_pairs if v > threshold]
        spike_pct     = len(spike_entries) / len(rt_pairs) * 100

        if spike_pct >= 5.0 and spike_entries:
            peak_rt = max(v for v, _ in spike_entries)
            services = list({_svc(e) for _, e in spike_entries if _svc(e)})
            evidence = [
                f"{e.get('httpMethod','?')} {e.get('httpPath','?')} → {v:.0f}ms"
                for v, e in sorted(spike_entries, key=lambda x: -x[0])[:3]
            ]
            findings.append(LogFinding(
                type              = "spike",
                severity          = "CRITICAL" if peak_rt > 10_000 else "HIGH" if peak_rt > 3_000 else "MEDIUM",
                pattern           = (
                    f"Response-time spike: {len(spike_entries)} requests "
                    f"exceeded {threshold:.0f}ms threshold "
                    f"(baseline mean: {mean_rt:.0f}ms, peak: {peak_rt:.0f}ms)"
                ),
                count             = len(spike_entries),
                confidence        = 0.85,
                evidence          = evidence,
                affected_services = services,
                metric            = "response_time_ms",
                baseline_value    = round(mean_rt, 1),
                peak_value        = round(peak_rt, 1),
                change_pct        = round((peak_rt - mean_rt) / max(mean_rt, 1) * 100, 1),
            ))

    # ── 2c. Log-volume spike ──────────────────────────────────────────────────
    if len(windows) >= 4:
        volumes = [w.total for w in windows]
        median_vol = statistics.median(volumes)
        for w in windows:
            if w.total >= max(2.5 * median_vol, 50):
                findings.append(LogFinding(
                    type           = "spike",
                    severity       = "MEDIUM",
                    pattern        = (
                        f"Log-volume spike at "
                        f"{w.window_start.strftime('%H:%M UTC')}: "
                        f"{w.total} entries in 5 min "
                        f"vs. median {median_vol:.0f}"
                    ),
                    count          = w.total,
                    confidence     = 0.75,
                    first_seen     = w.window_start.isoformat(),
                    metric         = "log_volume",
                    baseline_value = round(median_vol, 0),
                    peak_value     = float(w.total),
                    change_pct     = round((w.total - median_vol) / max(median_vol, 1) * 100, 1),
                ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 3 — Repeated Errors
# ─────────────────────────────────────────────────────────────────────────────

def detect_repeated_errors(logs: list[dict[str, Any]]) -> list[LogFinding]:
    """
    Detect high-frequency identical or structurally similar log messages.
    Messages are normalised to collapse volatile tokens (numbers, UUIDs, IPs)
    so that "Connection timeout after 5000ms" and "Connection timeout after 30000ms"
    map to the same pattern.

    Only ERROR/FATAL level entries are considered.
    """
    findings: list[LogFinding] = []
    if not logs:
        return findings

    error_logs = [e for e in logs if _level(e) in _ERROR_LEVELS]
    if not error_logs:
        return findings

    # Count normalised messages
    pattern_entries: dict[str, list[dict]] = defaultdict(list)
    for entry in error_logs:
        key = _normalize_msg(_msg(entry))
        if key:
            pattern_entries[key].append(entry)

    THRESHOLD = 5  # minimum occurrences to qualify
    for normalised, entries in pattern_entries.items():
        count = len(entries)
        if count < THRESHOLD:
            continue

        # Collect temporal info
        timestamps = sorted(filter(None, (_ts(e) for e in entries)))
        first_ts = timestamps[0].isoformat()  if timestamps else None
        last_ts  = timestamps[-1].isoformat() if timestamps else None
        services  = list(dict.fromkeys(_svc(e) for e in entries if _svc(e)))

        # Use the most common raw message as the display pattern
        raw_counts: Counter[str] = Counter(_msg(e)[:200] for e in entries)
        display_msg, _ = raw_counts.most_common(1)[0]
        evidence = [m for m, _ in raw_counts.most_common(3)]

        # Detect if it's a burst (all in a short window)
        if timestamps and len(timestamps) >= 2:
            span_min = (timestamps[-1] - timestamps[0]).total_seconds() / 60
            burst = span_min <= 5.0  # all within 5 minutes
        else:
            burst = False

        pattern_label = f"[BURST] " if burst else ""
        pattern_label += f'"{display_msg[:120]}" repeated {count}× '
        if burst:
            pattern_label += f"(burst: all within {span_min:.1f} min)"

        findings.append(LogFinding(
            type              = "repeated_error",
            severity          = _severity_from_count(count),
            pattern           = pattern_label,
            count             = count,
            confidence        = min(0.75 + count / 200, 0.96),
            evidence          = evidence,
            affected_services = services[:4],
            first_seen        = first_ts,
            last_seen         = last_ts,
        ))

    # Sort by count descending, return top 10
    findings.sort(key=lambda f: -f.count)
    return findings[:10]


# ─────────────────────────────────────────────────────────────────────────────
# Detector 4 — Timeout Patterns
# ─────────────────────────────────────────────────────────────────────────────

# Regex categories for timeout detection
_TIMEOUT_PATTERNS: list[tuple[re.Pattern, str, str]] = [
    # (compiled regex, category label, default severity)
    (re.compile(r"hikaripool.*(?:timeout|not available|timed out)", re.I),
     "HikariCP connection pool timeout",          "CRITICAL"),
    (re.compile(r"(?:connection|connect)\s+timeout", re.I),
     "Connection timeout",                         "HIGH"),
    (re.compile(r"(?:read|socket)\s*timeout", re.I),
     "Read/socket timeout",                        "HIGH"),
    (re.compile(r"(?:request|http|call)\s+timed?\s*out", re.I),
     "Request timeout",                            "HIGH"),
    (re.compile(r"ETIMEDOUT|ECONNRESET|EHOSTUNREACH", re.I),
     "Network-level timeout (ETIMEDOUT/ECONNRESET)", "HIGH"),
    (re.compile(r"net\.SocketTimeoutException", re.I),
     "java.net.SocketTimeoutException",            "HIGH"),
    (re.compile(r"io\.netty.*TimeoutException", re.I),
     "Netty connection/read timeout",              "HIGH"),
    (re.compile(r"gateway\s+timeout|504", re.I),
     "HTTP 504 Gateway Timeout",                   "HIGH"),
    (re.compile(r"(?:waiting|wait)\s+for\s+connection|pool\s+exhausted", re.I),
     "Connection pool wait / exhaustion",          "CRITICAL"),
    (re.compile(r"deadline\s+exceeded|context\s+deadline", re.I),
     "gRPC/context deadline exceeded",             "HIGH"),
]


def detect_timeout_patterns(logs: list[dict[str, Any]]) -> list[LogFinding]:
    """
    Detect timeout-related log signatures across all severities.
    Matches against a curated regex catalogue and groups results by category.
    """
    findings: list[LogFinding] = []
    if not logs:
        return findings

    # category → [matching entries]
    category_entries: dict[str, list[dict]] = defaultdict(list)
    category_severity: dict[str, str] = {}

    for entry in logs:
        msg = _msg(entry)
        for pattern_re, label, sev in _TIMEOUT_PATTERNS:
            if pattern_re.search(msg):
                category_entries[label].append(entry)
                category_severity[label] = sev  # last writer wins (all same anyway)

    for label, entries in category_entries.items():
        count    = len(entries)
        services = list(dict.fromkeys(_svc(e) for e in entries if _svc(e)))
        timestamps = sorted(filter(None, (_ts(e) for e in entries)))
        first_ts = timestamps[0].isoformat()  if timestamps else None
        last_ts  = timestamps[-1].isoformat() if timestamps else None
        evidence = [_msg(e)[:200] for e in entries[:3]]

        sev = category_severity.get(label, "HIGH")
        # Escalate if very frequent
        if count >= 50 and sev != "CRITICAL":
            sev = "CRITICAL"
        elif count >= 20 and sev == "HIGH":
            sev = "CRITICAL"

        findings.append(LogFinding(
            type              = "timeout",
            severity          = sev,
            pattern           = f"{label}: {count} occurrence(s)",
            count             = count,
            confidence        = min(0.80 + count / 200, 0.96),
            evidence          = evidence,
            affected_services = services[:4],
            first_seen        = first_ts,
            last_seen         = last_ts,
        ))

    findings.sort(key=lambda f: -f.count)
    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 5 — Database Errors
# ─────────────────────────────────────────────────────────────────────────────

_DB_PATTERNS: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"PSQLException|pg_error|postgresql", re.I),
     "PostgreSQL error",             "HIGH"),
    (re.compile(r"MySQLException|mysql.*error", re.I),
     "MySQL error",                  "HIGH"),
    (re.compile(r"JdbcSQLException|JdbcSQL|H2.*exception", re.I),
     "JDBC/H2 error",                "HIGH"),
    (re.compile(r"DataAccessException|DataIntegrityViolation", re.I),
     "Spring DataAccessException",   "HIGH"),
    (re.compile(r"hikaripool.*(error|exception|fail)", re.I),
     "HikariCP pool error",          "CRITICAL"),
    (re.compile(r"(?:connection|jdbc)\s+(?:refused|reset|closed|lost)", re.I),
     "JDBC connection refused/reset","CRITICAL"),
    (re.compile(r"(?:deadlock|lock wait timeout|lock.*timeout)", re.I),
     "Database deadlock / lock timeout", "CRITICAL"),
    (re.compile(r"(?:duplicate key|unique constraint|unique violation)", re.I),
     "Unique constraint violation",  "MEDIUM"),
    (re.compile(r"(?:foreign key|fk.*constraint|violates.*constraint)", re.I),
     "Foreign key / constraint violation", "MEDIUM"),
    (re.compile(r"relation.*does not exist|table.*not found|column.*not found", re.I),
     "Missing relation / column",    "HIGH"),
    (re.compile(r"statement timeout|query timeout|query.*canceled", re.I),
     "Statement / query timeout",    "HIGH"),
    (re.compile(r"remaining connection slots are reserved", re.I),
     "PostgreSQL: no connection slots available", "CRITICAL"),
    (re.compile(r"too many connections|max_connections", re.I),
     "Too many database connections","CRITICAL"),
    (re.compile(r"(?:could not connect|unable to acquire|cannot get connection)", re.I),
     "Unable to acquire DB connection", "CRITICAL"),
]


def detect_database_errors(logs: list[dict[str, Any]]) -> list[LogFinding]:
    """
    Detect database and connection-pool error signatures.
    Matches against a curated regex catalogue spanning PostgreSQL, MySQL,
    JDBC, HikariCP, Spring Data, and generic connection errors.
    """
    findings: list[LogFinding] = []
    if not logs:
        return findings

    category_entries: dict[str, list[dict]] = defaultdict(list)
    category_severity: dict[str, str] = {}

    for entry in logs:
        msg = _msg(entry)
        for pattern_re, label, sev in _DB_PATTERNS:
            if pattern_re.search(msg):
                category_entries[label].append(entry)
                category_severity[label] = sev

    for label, entries in category_entries.items():
        count    = len(entries)
        services = list(dict.fromkeys(_svc(e) for e in entries if _svc(e)))
        timestamps = sorted(filter(None, (_ts(e) for e in entries)))
        first_ts = timestamps[0].isoformat()  if timestamps else None
        last_ts  = timestamps[-1].isoformat() if timestamps else None
        evidence = [_msg(e)[:200] for e in entries[:3]]

        sev = category_severity.get(label, "HIGH")
        if count >= 30 and sev != "CRITICAL":
            sev = "CRITICAL"

        findings.append(LogFinding(
            type              = "database_error",
            severity          = sev,
            pattern           = f"{label}: {count} occurrence(s)",
            count             = count,
            confidence        = min(0.82 + count / 200, 0.97),
            evidence          = evidence,
            affected_services = services[:4],
            first_seen        = first_ts,
            last_seen         = last_ts,
        ))

    findings.sort(key=lambda f: -f.count)
    return findings
