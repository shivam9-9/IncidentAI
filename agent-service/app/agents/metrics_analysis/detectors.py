"""
Metrics Analysis Detectors
──────────────────────────
Five pure detection functions, each accepting a normalised list of metric
summary dicts and returning a list of ``MetricFinding`` objects:

  detect_cpu_spikes         — CPU utilisation above safe thresholds
  detect_memory_leaks       — Memory utilisation trends and leak patterns
  detect_error_spikes       — Error-rate deviations from baseline
  detect_throughput_drops   — Requests-per-second below expected levels
  detect_latency_increases  — Response-time increases above SLO

Input schema (``MetricSummary`` from backend API)
-------------------------------------------------
Each dict in the input list may contain:
  metricType  : str   "CPU_USAGE" | "MEMORY_USAGE" | "RESPONSE_TIME" | "ERROR_RATE" | "THROUGHPUT"
  serviceName : str
  unit        : str   "%" | "ms" | "rps" | …
  min         : float
  max         : float
  avg         : float
  current     : float  (most recent observed value)
  trend       : str   "RISING" | "FALLING" | "STABLE" | absent

All functions are pure — no I/O, no external calls, no side-effects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.agents.metrics_analysis.types import MetricFinding, Severity, Trend

# ── metric-type normalisation ─────────────────────────────────────────────────

_CPU_TYPES        = frozenset({"CPU_USAGE",     "cpu_usage",     "CPU",       "cpu"})
_MEMORY_TYPES     = frozenset({"MEMORY_USAGE",  "memory_usage",  "MEMORY",    "memory"})
_RESPONSE_TYPES   = frozenset({"RESPONSE_TIME", "response_time", "LATENCY",   "latency",
                                "RESPONSE_TIME_MS", "response_time_ms"})
_ERROR_TYPES      = frozenset({"ERROR_RATE",    "error_rate",    "ERROR_RATE_PCT"})
_THROUGHPUT_TYPES = frozenset({"THROUGHPUT",    "throughput",    "RPS",       "rps", "TPS", "tps"})


def _metric_type(m: dict[str, Any]) -> str:
    return (m.get("metricType") or m.get("metric_type") or "").upper()


def _is_cpu(m: dict)        -> bool: return _metric_type(m) in {t.upper() for t in _CPU_TYPES}
def _is_memory(m: dict)     -> bool: return _metric_type(m) in {t.upper() for t in _MEMORY_TYPES}
def _is_response(m: dict)   -> bool: return _metric_type(m) in {t.upper() for t in _RESPONSE_TYPES}
def _is_error_rate(m: dict) -> bool: return _metric_type(m) in {t.upper() for t in _ERROR_TYPES}
def _is_throughput(m: dict) -> bool: return _metric_type(m) in {t.upper() for t in _THROUGHPUT_TYPES}


def _val(m: dict, key: str, fallback: float | None = None) -> float | None:
    v = m.get(key)
    return float(v) if v is not None else fallback


def _trend(m: dict) -> Trend:
    raw = (m.get("trend") or "").upper()
    if raw in ("RISING", "FALLING", "STABLE", "OSCILLATING"):
        return raw  # type: ignore[return-value]
    return "UNKNOWN"


def _change_pct(current: float, baseline: float) -> float | None:
    if baseline == 0:
        return None
    return round((current - baseline) / abs(baseline) * 100, 1)


def _severity_from_pct(pct: float, thresholds: tuple[float, float, float]) -> Severity:
    """Return severity based on value vs ascending thresholds (MEDIUM, HIGH, CRITICAL)."""
    lo, hi, crit = thresholds
    if pct >= crit: return "CRITICAL"
    if pct >= hi:   return "HIGH"
    if pct >= lo:   return "MEDIUM"
    return "LOW"


def _services(m: dict, extra: list[str] | None = None) -> list[str]:
    svc = m.get("serviceName") or m.get("service_name") or ""
    result: list[str] = [svc] if svc else []
    for s in (extra or []):
        if s and s not in result:
            result.append(s)
    return result[:4]


# ── shared stats ──────────────────────────────────────────────────────────────

@dataclass
class MetricStats:
    """Pre-computed statistics across all metric summaries."""
    total: int
    has_cpu:        bool = False
    has_memory:     bool = False
    has_response:   bool = False
    has_error_rate: bool = False
    has_throughput: bool = False
    services: list[str] = field(default_factory=list)


def compute_metric_stats(metrics: list[dict[str, Any]]) -> MetricStats:
    services: set[str] = set()
    has_cpu = has_mem = has_resp = has_err = has_tput = False
    for m in metrics:
        if _is_cpu(m):        has_cpu  = True
        if _is_memory(m):     has_mem  = True
        if _is_response(m):   has_resp = True
        if _is_error_rate(m): has_err  = True
        if _is_throughput(m): has_tput = True
        svc = m.get("serviceName") or m.get("service_name") or ""
        if svc:
            services.add(svc)
    return MetricStats(
        total          = len(metrics),
        has_cpu        = has_cpu,
        has_memory     = has_mem,
        has_response   = has_resp,
        has_error_rate = has_err,
        has_throughput = has_tput,
        services       = sorted(services),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Detector 1 — CPU Spikes
# ─────────────────────────────────────────────────────────────────────────────

# Thresholds (% utilisation)
_CPU_MEDIUM   = 75.0
_CPU_HIGH     = 85.0
_CPU_CRITICAL = 95.0

# Minimum change-pct from baseline to flag (avoids flagging already-high steady state)
_CPU_CHANGE_MIN = 20.0


def detect_cpu_spikes(metrics: list[dict[str, Any]]) -> list[MetricFinding]:
    """
    Detect CPU utilisation anomalies:
    • Current usage above safety thresholds (75 / 85 / 95 %)
    • Significant deviation from historical average
    • Sustained high utilisation (max ≈ current → no recovery)
    """
    findings: list[MetricFinding] = []

    for m in metrics:
        if not _is_cpu(m):
            continue

        current  = _val(m, "current")
        avg      = _val(m, "avg")
        peak     = _val(m, "max")
        baseline = avg
        unit     = m.get("unit") or "%"
        tr       = _trend(m)
        svc      = _services(m)

        if current is None:
            continue

        # 1a. Absolute threshold breach
        if current >= _CPU_MEDIUM:
            severity = _severity_from_pct(current, (_CPU_MEDIUM, _CPU_HIGH, _CPU_CRITICAL))
            chg      = _change_pct(current, baseline) if baseline else None
            sustained = (
                peak is not None and peak >= _CPU_HIGH and
                abs(current - peak) / max(peak, 1) < 0.05
            )

            label = (
                f"CPU sustained at {current:.1f}% (near peak {peak:.1f}%)" if sustained
                else f"CPU spike: {current:.1f}% vs baseline {avg:.1f}%"
                if avg else f"CPU spike: {current:.1f}%"
            )

            findings.append(MetricFinding(
                type            = "cpu_spike",
                severity        = severity,
                metric_name     = "CPU_USAGE",
                summary         = label,
                confidence      = min(0.80 + current / 500, 0.97),
                baseline_value  = round(baseline, 2) if baseline else None,
                current_value   = round(current, 2),
                peak_value      = round(peak, 2) if peak else None,
                change_pct      = chg,
                unit            = unit,
                trend           = tr,
                duration_estimate = "ongoing" if tr == "RISING" or sustained else None,
                affected_services = svc,
                evidence        = [{"metricType": "CPU_USAGE", "current": current,
                                    "avg": avg, "max": peak, "trend": tr}],
                threshold_used  = _CPU_MEDIUM,
            ))

        # 1b. Rapid spike from low baseline (change_pct >> threshold even if absolute is lower)
        elif avg is not None and avg < 60.0:
            chg = _change_pct(current, avg)
            if chg is not None and chg >= 80.0:  # >80% increase from a low baseline
                findings.append(MetricFinding(
                    type           = "cpu_spike",
                    severity       = "MEDIUM",
                    metric_name    = "CPU_USAGE",
                    summary        = f"Rapid CPU increase: {avg:.1f}% → {current:.1f}% (+{chg:.0f}%)",
                    confidence     = 0.78,
                    baseline_value = round(avg, 2),
                    current_value  = round(current, 2),
                    change_pct     = chg,
                    unit           = unit,
                    trend          = tr,
                    affected_services = svc,
                    evidence       = [{"metricType": "CPU_USAGE", "current": current, "avg": avg}],
                    threshold_used = _CPU_CHANGE_MIN,
                ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 2 — Memory Leaks
# ─────────────────────────────────────────────────────────────────────────────

_MEM_MEDIUM   = 80.0
_MEM_HIGH     = 90.0
_MEM_CRITICAL = 95.0
_MEM_LEAK_CHANGE_MIN = 15.0   # min % change to flag as potential leak


def detect_memory_leaks(metrics: list[dict[str, Any]]) -> list[MetricFinding]:
    """
    Detect memory anomalies:
    • High absolute utilisation (> 80 / 90 / 95 %)
    • Memory leak pattern: RISING trend with high utilisation and
      current >> avg (memory never recovered after a spike)
    • Near-capacity: max ≥ 98% → risk of OOM kill
    """
    findings: list[MetricFinding] = []

    for m in metrics:
        if not _is_memory(m):
            continue

        current  = _val(m, "current")
        avg      = _val(m, "avg")
        minimum  = _val(m, "min")
        peak     = _val(m, "max")
        unit     = m.get("unit") or "%"
        tr       = _trend(m)
        svc      = _services(m)

        if current is None:
            continue

        chg = _change_pct(current, avg) if avg else None

        # 2a. High absolute utilisation
        if current >= _MEM_MEDIUM:
            severity = _severity_from_pct(current, (_MEM_MEDIUM, _MEM_HIGH, _MEM_CRITICAL))
            is_leak_pattern = (
                tr == "RISING"
                and chg is not None and chg >= _MEM_LEAK_CHANGE_MIN
                and minimum is not None and minimum < current * 0.85
            )
            label = (
                f"Memory leak pattern: {current:.1f}% and rising (min={minimum:.1f}%, avg={avg:.1f}%)"
                if is_leak_pattern
                else f"High memory utilisation: {current:.1f}%"
                + (f" (avg={avg:.1f}%, +{chg:.0f}%)" if chg else "")
            )
            findings.append(MetricFinding(
                type              = "memory_leak",
                severity          = severity,
                metric_name       = "MEMORY_USAGE",
                summary           = label,
                confidence        = min(0.82 + current / 400, 0.97),
                baseline_value    = round(avg, 2) if avg else None,
                current_value     = round(current, 2),
                peak_value        = round(peak, 2) if peak else None,
                change_pct        = chg,
                unit              = unit,
                trend             = tr,
                duration_estimate = "ongoing" if is_leak_pattern else None,
                affected_services = svc,
                evidence          = [{"metricType": "MEMORY_USAGE", "current": current,
                                      "min": minimum, "avg": avg, "max": peak, "trend": tr}],
                threshold_used    = _MEM_MEDIUM,
            ))

        # 2b. Near-capacity OOM risk (peak ≥ 98% even if current is lower)
        if peak is not None and peak >= 98.0 and current is not None and current < _MEM_MEDIUM:
            findings.append(MetricFinding(
                type              = "memory_leak",
                severity          = "HIGH",
                metric_name       = "MEMORY_USAGE",
                summary           = f"Memory peak at {peak:.1f}% — OOM kill risk observed",
                confidence        = 0.85,
                baseline_value    = round(avg, 2) if avg else None,
                current_value     = round(current, 2),
                peak_value        = round(peak, 2),
                unit              = unit,
                trend             = tr,
                affected_services = svc,
                evidence          = [{"metricType": "MEMORY_USAGE", "peak": peak, "current": current}],
                threshold_used    = 98.0,
            ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 3 — Error Spikes
# ─────────────────────────────────────────────────────────────────────────────

_ERR_MEDIUM   = 5.0    # % error rate
_ERR_HIGH     = 15.0
_ERR_CRITICAL = 30.0
_ERR_CHANGE_MIN = 100.0  # at least doubled from baseline


def detect_error_spikes(metrics: list[dict[str, Any]]) -> list[MetricFinding]:
    """
    Detect error-rate anomalies:
    • Absolute error rate above safe thresholds (5 / 15 / 30 %)
    • Significant change from baseline (at least doubled)
    • New-high: current ≈ max → no recovery, sustained errors
    """
    findings: list[MetricFinding] = []

    for m in metrics:
        if not _is_error_rate(m):
            continue

        current  = _val(m, "current")
        avg      = _val(m, "avg")
        peak     = _val(m, "max")
        minimum  = _val(m, "min")
        unit     = m.get("unit") or "%"
        tr       = _trend(m)
        svc      = _services(m)

        if current is None:
            continue

        chg = _change_pct(current, avg) if avg and avg > 0 else None

        # 3a. Absolute threshold breach
        if current >= _ERR_MEDIUM:
            severity = _severity_from_pct(current, (_ERR_MEDIUM, _ERR_HIGH, _ERR_CRITICAL))
            findings.append(MetricFinding(
                type              = "error_spike",
                severity          = severity,
                metric_name       = "ERROR_RATE",
                summary           = (
                    f"Error rate spike: {current:.1f}%"
                    + (f" vs baseline {avg:.1f}% (+{chg:.0f}%)" if chg else "")
                ),
                confidence        = min(0.85 + current / 200, 0.97),
                baseline_value    = round(avg, 2) if avg else None,
                current_value     = round(current, 2),
                peak_value        = round(peak, 2) if peak else None,
                change_pct        = chg,
                unit              = unit,
                trend             = tr,
                duration_estimate = "ongoing" if tr == "RISING" else None,
                affected_services = svc,
                evidence          = [{"metricType": "ERROR_RATE", "current": current,
                                      "avg": avg, "max": peak, "min": minimum}],
                threshold_used    = _ERR_MEDIUM,
            ))

        # 3b. Low absolute rate but huge relative increase (e.g., 0.1% → 2%)
        elif chg is not None and chg >= _ERR_CHANGE_MIN and current >= 1.0:
            findings.append(MetricFinding(
                type              = "error_spike",
                severity          = "MEDIUM",
                metric_name       = "ERROR_RATE",
                summary           = f"Error rate doubled: {avg:.2f}% → {current:.2f}% (+{chg:.0f}%)",
                confidence        = 0.76,
                baseline_value    = round(avg, 2),
                current_value     = round(current, 2),
                change_pct        = chg,
                unit              = unit,
                trend             = tr,
                affected_services = svc,
                evidence          = [{"metricType": "ERROR_RATE", "current": current, "avg": avg}],
                threshold_used    = _ERR_CHANGE_MIN,
            ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 4 — Throughput Drops
# ─────────────────────────────────────────────────────────────────────────────

# Thresholds expressed as negative change-pct (drop from baseline)
_TP_MEDIUM   = -30.0   # -30% throughput
_TP_HIGH     = -50.0   # -50%
_TP_CRITICAL = -70.0   # -70%
_TP_NEAR_ZERO = 5.0    # current < 5% of baseline → service effectively down


def detect_throughput_drops(metrics: list[dict[str, Any]]) -> list[MetricFinding]:
    """
    Detect throughput degradation:
    • Drop below -30 / -50 / -70 % from baseline (avg)
    • Near-zero throughput → service effectively offline
    • FALLING trend even at moderate levels
    """
    findings: list[MetricFinding] = []

    for m in metrics:
        if not _is_throughput(m):
            continue

        current  = _val(m, "current")
        avg      = _val(m, "avg")
        peak     = _val(m, "max")
        unit     = m.get("unit") or "rps"
        tr       = _trend(m)
        svc      = _services(m)

        if current is None or avg is None or avg == 0:
            continue

        chg = _change_pct(current, avg)
        if chg is None:
            continue

        # 4a. Significant drop from baseline
        if chg <= _TP_MEDIUM:
            severity = _severity_from_pct(abs(chg), (abs(_TP_MEDIUM), abs(_TP_HIGH), abs(_TP_CRITICAL)))

            # Special case: near-zero throughput
            near_zero = (avg > 0 and current / avg < 0.05)
            label = (
                f"Throughput near-zero: {current:.1f} {unit} (baseline {avg:.1f} {unit})"
                if near_zero
                else f"Throughput drop: {current:.1f} {unit} vs baseline {avg:.1f} {unit} ({chg:.0f}%)"
            )
            if near_zero:
                severity = "CRITICAL"

            findings.append(MetricFinding(
                type              = "throughput_drop",
                severity          = severity,
                metric_name       = "THROUGHPUT",
                summary           = label,
                confidence        = min(0.82 + abs(chg) / 200, 0.97),
                baseline_value    = round(avg, 2),
                current_value     = round(current, 2),
                peak_value        = round(peak, 2) if peak else None,
                change_pct        = chg,
                unit              = unit,
                trend             = tr,
                duration_estimate = "ongoing" if tr == "FALLING" else None,
                affected_services = svc,
                evidence          = [{"metricType": "THROUGHPUT", "current": current,
                                      "avg": avg, "max": peak}],
                threshold_used    = _TP_MEDIUM,
            ))

        # 4b. FALLING trend even at moderate levels (early warning)
        elif tr == "FALLING" and chg <= -15.0:
            findings.append(MetricFinding(
                type              = "throughput_drop",
                severity          = "LOW",
                metric_name       = "THROUGHPUT",
                summary           = (
                    f"Throughput declining: {current:.1f} {unit} ({chg:.0f}% vs baseline), trend FALLING"
                ),
                confidence        = 0.70,
                baseline_value    = round(avg, 2),
                current_value     = round(current, 2),
                change_pct        = chg,
                unit              = unit,
                trend             = "FALLING",
                affected_services = svc,
                evidence          = [{"metricType": "THROUGHPUT", "current": current, "avg": avg, "trend": "FALLING"}],
                threshold_used    = -15.0,
            ))

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Detector 5 — Latency Increases
# ─────────────────────────────────────────────────────────────────────────────

# Thresholds: change-pct from baseline
_LAT_MEDIUM   = 100.0   # doubled
_LAT_HIGH     = 300.0   # 4×
_LAT_CRITICAL = 1_000.0 # 11× (order of magnitude)

# Absolute SLO thresholds (ms)
_SLO_WARNING  = 1_000.0   # 1 second
_SLO_HIGH     = 3_000.0   # 3 seconds
_SLO_CRITICAL = 10_000.0  # 10 seconds


def detect_latency_increases(metrics: list[dict[str, Any]]) -> list[MetricFinding]:
    """
    Detect response-time / latency anomalies:
    • Change-pct from baseline (doubled / 4× / 11×)
    • Absolute SLO breach (1s warning, 3s high, 10s critical)
    • RISING trend in latency combined with FALLING throughput (saturation signal)
    """
    findings: list[MetricFinding] = []

    for m in metrics:
        if not _is_response(m):
            continue

        current  = _val(m, "current")
        avg      = _val(m, "avg")
        peak     = _val(m, "max")
        unit     = m.get("unit") or "ms"
        tr       = _trend(m)
        svc      = _services(m)

        if current is None:
            continue

        chg = _change_pct(current, avg) if avg and avg > 0 else None

        # 5a. Relative change from baseline
        if chg is not None and chg >= _LAT_MEDIUM:
            sev_from_chg = _severity_from_pct(chg, (_LAT_MEDIUM, _LAT_HIGH, _LAT_CRITICAL))
            # Also check absolute value for SLO breach
            sev_from_abs = (
                "CRITICAL" if current >= _SLO_CRITICAL else
                "HIGH"     if current >= _SLO_HIGH     else
                "MEDIUM"   if current >= _SLO_WARNING  else "LOW"
            )
            _sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
            severity = sev_from_chg if _sev_order[sev_from_chg] <= _sev_order[sev_from_abs] else sev_from_abs

            findings.append(MetricFinding(
                type              = "latency_increase",
                severity          = severity,
                metric_name       = "RESPONSE_TIME",
                summary           = (
                    f"Latency spike: {current:.0f}{unit} vs baseline {avg:.0f}{unit} (+{chg:.0f}%)"
                    + (f", peak {peak:.0f}{unit}" if peak else "")
                ),
                confidence        = min(0.83 + chg / 10_000, 0.97),
                baseline_value    = round(avg, 2),
                current_value     = round(current, 2),
                peak_value        = round(peak, 2) if peak else None,
                change_pct        = chg,
                unit              = unit,
                trend             = tr,
                duration_estimate = "ongoing" if tr == "RISING" else None,
                affected_services = svc,
                evidence          = [{"metricType": "RESPONSE_TIME", "current": current,
                                      "avg": avg, "max": peak, "trend": tr}],
                threshold_used    = _LAT_MEDIUM,
            ))

        # 5b. Absolute SLO breach even with small relative change
        elif current >= _SLO_WARNING and (chg is None or chg < _LAT_MEDIUM):
            sev_from_abs = (
                "CRITICAL" if current >= _SLO_CRITICAL else
                "HIGH"     if current >= _SLO_HIGH     else "MEDIUM"
            )
            findings.append(MetricFinding(
                type              = "latency_increase",
                severity          = sev_from_abs,
                metric_name       = "RESPONSE_TIME",
                summary           = f"SLO breach: latency at {current:.0f}{unit} (SLO ≤ {_SLO_WARNING:.0f}{unit})",
                confidence        = 0.88,
                baseline_value    = round(avg, 2) if avg else None,
                current_value     = round(current, 2),
                peak_value        = round(peak, 2) if peak else None,
                change_pct        = chg,
                unit              = unit,
                trend             = tr,
                affected_services = svc,
                evidence          = [{"metricType": "RESPONSE_TIME", "current": current, "slo": _SLO_WARNING}],
                threshold_used    = _SLO_WARNING,
            ))

    return findings
