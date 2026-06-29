"""
Evidence Correlator
───────────────────
Ingests structured findings from the three upstream agents
(incident_analysis, log_analysis, metrics_analysis) and produces a flat,
weighted list of ``EvidenceItem`` objects ready for hypothesis scoring.

Weight assignments
------------------
Evidence weights reflect how strongly each signal indicates a root cause:

  Metric CRITICAL:       0.30
  Metric correlation:    0.35   (cross-signal already verified)
  Metric HIGH:           0.20
  Metric MEDIUM:         0.10
  Log CRITICAL:          0.25
  Log HIGH:              0.15
  Log MEDIUM:            0.08
  Incident metadata:     0.12
  Time-correlation:      0.15   (log first_error_at aligns with metric spike)

All functions are pure — no I/O, no side-effects.
"""

from __future__ import annotations

from typing import Any

from app.agents.root_cause_analysis.types import EvidenceItem, Severity

# ── weight tables ─────────────────────────────────────────────────────────────

_LOG_WEIGHTS: dict[str, float] = {
    "CRITICAL": 0.25,
    "HIGH":     0.15,
    "MEDIUM":   0.08,
    "LOW":      0.04,
}

_METRIC_WEIGHTS: dict[str, float] = {
    "CRITICAL": 0.30,
    "HIGH":     0.20,
    "MEDIUM":   0.10,
    "LOW":      0.05,
}

_CORRELATION_WEIGHT = 0.35   # cross-signal correlation findings carry extra weight


def _coerce_severity(raw: str) -> Severity:
    upper = (raw or "").upper()
    if upper in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
        return upper  # type: ignore[return-value]
    return "MEDIUM"


# ─────────────────────────────────────────────────────────────────────────────
# Log evidence extraction
# ─────────────────────────────────────────────────────────────────────────────

def extract_log_evidence(log_analysis: dict[str, Any]) -> list[EvidenceItem]:
    """
    Convert log_analysis["findings"] (list[LogFinding dicts]) into EvidenceItems.
    Also synthesise backward-compat evidence from error_patterns / top_errors.
    """
    items: list[EvidenceItem] = []

    # ── structured log findings (from LogAnalysisEngine) ─────────────────────
    for f in log_analysis.get("findings") or log_analysis.get("log_findings") or []:
        finding_type = f.get("type", "anomaly")
        sev          = _coerce_severity(f.get("severity", "MEDIUM"))
        summary      = f.get("summary") or f.get("pattern") or finding_type
        weight       = _LOG_WEIGHTS.get(sev, 0.08)

        items.append(EvidenceItem(
            source   = "LOG",
            type     = finding_type,
            severity = sev,
            summary  = summary[:200],
            weight   = weight,
            detail   = {
                "count":     f.get("count"),
                "pattern":   f.get("pattern"),
                "services":  f.get("affected_services"),
                "confidence": f.get("confidence"),
            },
        ))

    # ── aggregate stats (backward-compat path when findings list is absent) ───
    if not items:
        error_rate = log_analysis.get("error_rate_pct", 0.0)
        patterns   = (log_analysis.get("error_patterns") or [])[:3]
        top_errors = (log_analysis.get("top_errors") or [])[:3]

        if error_rate >= 20.0:
            items.append(EvidenceItem(
                source="LOG", type="anomaly", severity="CRITICAL",
                summary=f"Log error rate elevated at {error_rate:.1f}%",
                weight=_LOG_WEIGHTS["CRITICAL"],
                detail={"error_rate_pct": error_rate},
            ))
        elif error_rate >= 5.0:
            items.append(EvidenceItem(
                source="LOG", type="anomaly", severity="HIGH",
                summary=f"Log error rate elevated at {error_rate:.1f}%",
                weight=_LOG_WEIGHTS["HIGH"],
                detail={"error_rate_pct": error_rate},
            ))

        for p in patterns:
            items.append(EvidenceItem(
                source="LOG", type="repeated_error", severity="HIGH",
                summary=f"Repeated error pattern: {p}",
                weight=_LOG_WEIGHTS["HIGH"],
                detail={"pattern": p},
            ))

        if top_errors and not patterns:
            items.append(EvidenceItem(
                source="LOG", type="anomaly", severity="MEDIUM",
                summary=f"Top error: {top_errors[0]}",
                weight=_LOG_WEIGHTS["MEDIUM"],
                detail={"top_errors": top_errors},
            ))

    # ── temporal evidence ─────────────────────────────────────────────────────
    first_error = log_analysis.get("first_error_at")
    if first_error:
        items.append(EvidenceItem(
            source="LOG", type="temporal",
            severity="MEDIUM",
            summary=f"First error recorded at {first_error}",
            weight=0.05,
            detail={"first_error_at": first_error},
        ))

    return items


# ─────────────────────────────────────────────────────────────────────────────
# Metric evidence extraction
# ─────────────────────────────────────────────────────────────────────────────

def extract_metric_evidence(metrics_analysis: dict[str, Any]) -> list[EvidenceItem]:
    """
    Convert metrics_analysis["findings"] (list[MetricFinding dicts]) into EvidenceItems.
    Falls back to the old anomalies list for backward compat.
    """
    items: list[EvidenceItem] = []

    # ── structured metric findings (from MetricsAnalysisEngine) ──────────────
    for f in metrics_analysis.get("findings") or metrics_analysis.get("metric_findings") or []:
        finding_type = f.get("type", "anomaly")
        sev          = _coerce_severity(f.get("severity", "MEDIUM"))
        summary      = f.get("summary") or f.get("metric_name") or finding_type
        weight       = (
            _CORRELATION_WEIGHT
            if finding_type == "correlation"
            else _METRIC_WEIGHTS.get(sev, 0.10)
        )

        items.append(EvidenceItem(
            source   = "METRICS" if finding_type != "correlation" else "CORRELATION",
            type     = finding_type,
            severity = sev,
            summary  = summary[:200],
            weight   = weight,
            detail   = {
                "metric_name":    f.get("metric_name"),
                "change_pct":     f.get("change_pct"),
                "current_value":  f.get("current_value"),
                "baseline_value": f.get("baseline_value"),
                "correlated":     f.get("correlated_metrics"),
            },
        ))

    # ── backward-compat: old anomalies list ───────────────────────────────────
    if not items:
        for a in (metrics_analysis.get("anomalies") or [])[:5]:
            metric = a.get("metric", "unknown")
            chg    = a.get("change_pct", 0.0)
            sev: Severity = (
                "CRITICAL" if abs(chg) >= 200 else
                "HIGH"     if abs(chg) >= 80  else "MEDIUM"
            )
            items.append(EvidenceItem(
                source="METRICS", type="anomaly",
                severity=sev,
                summary=f"{metric} deviated {chg:+.1f}% from baseline",
                weight=_METRIC_WEIGHTS.get(sev, 0.10),
                detail={"metric": metric, "change_pct": chg,
                        "current": a.get("current"), "baseline": a.get("baseline")},
            ))

    return items


# ─────────────────────────────────────────────────────────────────────────────
# Incident metadata evidence
# ─────────────────────────────────────────────────────────────────────────────

def extract_incident_evidence(incident_analysis: dict[str, Any]) -> list[EvidenceItem]:
    """
    Extract lightweight EvidenceItems from incident_analysis metadata.
    These carry lower weight than signal-derived evidence.
    """
    items: list[EvidenceItem] = []

    incident_type = incident_analysis.get("incident_type", "")
    components    = incident_analysis.get("affected_components") or []
    sev_assess    = incident_analysis.get("severity_assessment", "")
    confidence    = incident_analysis.get("confidence", 0.0)

    if incident_type:
        items.append(EvidenceItem(
            source="INCIDENT", type="classification",
            severity="MEDIUM",
            summary=f"Incident classified as '{incident_type}'"
            + (f" affecting {', '.join(components[:3])}" if components else ""),
            weight=0.12,
            detail={"incident_type": incident_type, "components": components,
                    "confidence": confidence},
        ))

    if sev_assess:
        items.append(EvidenceItem(
            source="INCIDENT", type="severity",
            severity="MEDIUM",
            summary=f"Severity assessment: {sev_assess}",
            weight=0.08,
            detail={"severity_assessment": sev_assess},
        ))

    return items


# ─────────────────────────────────────────────────────────────────────────────
# Time-correlation evidence
# ─────────────────────────────────────────────────────────────────────────────

def extract_temporal_correlation(
    log_analysis: dict[str, Any],
    metrics_analysis: dict[str, Any],
) -> list[EvidenceItem]:
    """
    Produce a temporal-correlation EvidenceItem when log first_error_at aligns
    with metrics incident_start_estimate.  This multi-signal correlation is strong.
    """
    log_ts    = log_analysis.get("first_error_at")
    metric_ts = metrics_analysis.get("incident_start_estimate")

    if log_ts and metric_ts and log_ts == metric_ts:
        return [EvidenceItem(
            source="CORRELATION", type="temporal_alignment",
            severity="HIGH",
            summary=(
                f"Log first error and metric anomaly onset both recorded at {log_ts} "
                "— strong temporal correlation across signal sources"
            ),
            weight=0.15,
            detail={"log_first_error_at": log_ts, "metric_start": metric_ts},
        )]
    return []


# ─────────────────────────────────────────────────────────────────────────────
# Aggregate services
# ─────────────────────────────────────────────────────────────────────────────

def collect_affected_services(
    incident_analysis: dict[str, Any],
    log_analysis:      dict[str, Any],
    metrics_analysis:  dict[str, Any],
    base_service:      str = "",
) -> list[str]:
    """
    Deduplicated union of all affected service names from every upstream source.
    """
    seen: dict[str, None] = {}

    def _add(svc: str) -> None:
        svc = svc.strip()
        if svc and svc not in seen:
            seen[svc] = None

    if base_service:
        _add(base_service)

    for svc in (incident_analysis.get("affected_components") or []):
        _add(svc)
    for svc in (log_analysis.get("anomalous_services") or log_analysis.get("unique_services") or []):
        _add(svc)
    for svc in (metrics_analysis.get("affected_services") or []):
        _add(svc)

    return list(seen.keys())[:8]


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def correlate_evidence(
    incident_analysis: dict[str, Any],
    log_analysis:      dict[str, Any],
    metrics_analysis:  dict[str, Any],
    base_service:      str = "",
) -> tuple[list[EvidenceItem], list[str]]:
    """
    Build the full evidence list and affected-services list.

    Returns
    -------
    (evidence_items, affected_services)
    """
    items: list[EvidenceItem] = [
        *extract_incident_evidence(incident_analysis),
        *extract_log_evidence(log_analysis),
        *extract_metric_evidence(metrics_analysis),
        *extract_temporal_correlation(log_analysis, metrics_analysis),
    ]

    # Sort by weight descending so the most significant evidence is first
    items.sort(key=lambda e: e.weight, reverse=True)

    services = collect_affected_services(
        incident_analysis, log_analysis, metrics_analysis, base_service
    )

    return items, services
