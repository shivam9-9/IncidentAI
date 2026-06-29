"""
Report Builder
──────────────
Assembles a complete ``RcaReport`` from the investigation state dicts produced
by all upstream agents.  All methods are pure — no I/O, no rendering.

Input
-----
The builder consumes exactly the TypedDict fields that exist in
``InvestigationState`` after the full workflow completes:

  incident_title / incident_description / severity / service_name
  incident_analysis, log_analysis, metrics_analysis
  root_cause_analysis, recommendation_result, recommendations
  findings  (accumulated AgentFinding list)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.agents.report.types import (
    EvidenceEntry,
    ImpactSummary,
    RcaReport,
    RecommendationEntry,
    TimelineEvent,
)

# ── helpers ───────────────────────────────────────────────────────────────────

def _str(v: Any, default: str = "") -> str:
    return str(v).strip() if v is not None else default


def _list(v: Any) -> list:
    return v if isinstance(v, list) else []


def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _severity_label(sev: str) -> str:
    return sev.upper() if sev else "HIGH"


# ── timeline assembly ─────────────────────────────────────────────────────────

def _build_timeline(
    log_analysis:     dict[str, Any],
    metrics_analysis: dict[str, Any],
    root_cause:       dict[str, Any],
    findings:         list[dict[str, Any]],
    now_str:          str,
) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []

    # First error from logs
    first_err = log_analysis.get("first_error_at")
    if first_err:
        events.append(TimelineEvent(
            timestamp=first_err, relative_ts="T+0",
            event="First error recorded in application logs",
            source="LOG", severity="ERROR",
        ))

    # Metric onset
    metric_start = metrics_analysis.get("incident_start_estimate")
    if metric_start and metric_start != first_err:
        events.append(TimelineEvent(
            timestamp=metric_start, relative_ts="T+0",
            event="Metric anomaly onset detected (latency / error-rate spike)",
            source="METRICS", severity="WARNING",
        ))

    # Top log findings
    for f in _list(log_analysis.get("findings") or log_analysis.get("log_findings"))[:3]:
        ts = f.get("detected_at") or f.get("first_seen") or first_err or "Unknown"
        sev = f.get("severity", "WARNING")
        events.append(TimelineEvent(
            timestamp=ts,
            event=f.get("summary", f.get("type", "log finding")),
            source="LOG",
            severity="CRITICAL" if sev == "CRITICAL" else ("ERROR" if sev == "HIGH" else "WARNING"),
        ))

    # Top metric findings (non-correlation)
    for f in _list(metrics_analysis.get("findings") or [])[:3]:
        if f.get("type") == "correlation":
            continue
        ts = f.get("detected_at") or metric_start or first_err or "Unknown"
        sev = f.get("severity", "WARNING")
        events.append(TimelineEvent(
            timestamp=ts,
            event=f.get("summary", f.get("type", "metric finding")),
            source="METRICS",
            severity="CRITICAL" if sev == "CRITICAL" else ("ERROR" if sev == "HIGH" else "WARNING"),
        ))

    # Detection event
    events.append(TimelineEvent(
        timestamp="~5–15 min after first error",
        event="Incident detected and investigation workflow triggered",
        source="DETECTION", severity="WARNING",
        relative_ts="T+5–15 min",
    ))

    # Agent completion events (from findings)
    agent_order = ["incident_analyzer", "log_analyzer", "metrics_analyzer",
                   "root_cause_analyzer", "recommendation_generator", "report_generator"]
    agent_labels = {
        "incident_analyzer":       "Incident classification complete",
        "log_analyzer":            "Log analysis complete — anomalies and patterns identified",
        "metrics_analyzer":        "Metrics analysis complete — performance anomalies quantified",
        "root_cause_analyzer":     "Root cause identified with supporting evidence chain",
        "recommendation_generator": "Remediation recommendations generated (3-tier plan)",
        "report_generator":        "RCA report compiled and exported",
    }
    seen = set()
    for agent in agent_order:
        if any(f.get("agent_name") == agent for f in findings) and agent not in seen:
            seen.add(agent)
            events.append(TimelineEvent(
                timestamp=now_str,
                event=agent_labels.get(agent, f"{agent} completed"),
                source="SYSTEM", severity="INFO",
            ))

    # Resolution marker
    events.append(TimelineEvent(
        timestamp=now_str,
        event="Investigation complete — see recommendations for remediation steps",
        source="RESOLUTION", severity="INFO",
        relative_ts="Now",
    ))

    return events


# ── evidence assembly ─────────────────────────────────────────────────────────

def _build_evidence(
    root_cause:       dict[str, Any],
    log_analysis:     dict[str, Any],
    metrics_analysis: dict[str, Any],
) -> list[EvidenceEntry]:
    entries: list[EvidenceEntry] = []
    seen_summaries: set[str] = set()

    def _add(e: EvidenceEntry) -> None:
        key = e.summary[:60]
        if key not in seen_summaries:
            seen_summaries.add(key)
            entries.append(e)

    # RCA evidence items (already correlated and weighted)
    for item in _list(root_cause.get("evidence") or root_cause.get("evidence_items"))[:6]:
        _add(EvidenceEntry(
            source   = _str(item.get("source", "UNKNOWN")),
            type     = _str(item.get("type", "finding")),
            severity = _str(item.get("severity", "HIGH")),
            summary  = _str(item.get("summary", "")),
            weight   = float(item.get("weight", 0.0)),
            detail   = _dict(item.get("detail")),
        ))

    # Supplement with top metric findings not already in RCA evidence
    for f in _list(metrics_analysis.get("findings"))[:4]:
        if f.get("type") == "correlation":
            src = "CORRELATION"
        else:
            src = "METRICS"
        _add(EvidenceEntry(
            source   = src,
            type     = _str(f.get("type", "metric")),
            severity = _str(f.get("severity", "HIGH")),
            summary  = _str(f.get("summary", f.get("metric_name", "metric finding"))),
            weight   = 0.25,
            detail   = {
                "metric_name":   f.get("metric_name"),
                "change_pct":    f.get("change_pct"),
                "current_value": f.get("current_value"),
            },
        ))

    # Supplement with top log findings
    for f in _list(log_analysis.get("findings") or log_analysis.get("log_findings"))[:3]:
        _add(EvidenceEntry(
            source   = "LOG",
            type     = _str(f.get("type", "log")),
            severity = _str(f.get("severity", "HIGH")),
            summary  = _str(f.get("summary", f.get("pattern", "log finding"))),
            weight   = 0.15,
            detail   = {
                "count":   f.get("count"),
                "pattern": f.get("pattern"),
            },
        ))

    return entries[:10]


# ── impact assembly ───────────────────────────────────────────────────────────

def _build_impact(
    severity:         str,
    service_name:     str,
    log_analysis:     dict[str, Any],
    metrics_analysis: dict[str, Any],
    root_cause:       dict[str, Any],
) -> ImpactSummary:
    affected = list(dict.fromkeys(filter(None, [
        service_name,
        *_list(root_cause.get("affectedServices") or root_cause.get("affected_services")),
        *_list(log_analysis.get("anomalous_services")),
        *_list(metrics_analysis.get("affected_services")),
    ])))[:6]

    err_rate    = log_analysis.get("error_rate_pct")
    lat_spike   = metrics_analysis.get("latency_spike")
    tput_drop   = metrics_analysis.get("throughput_drop")
    cpu_spike   = metrics_analysis.get("cpu_spike")
    mem_spike   = metrics_analysis.get("memory_spike")
    err_spike   = metrics_analysis.get("error_rate_spike")

    # Derive error rate change from metrics if log gives a percentage not a delta
    err_rate_change = err_spike if err_spike is not None else (
        err_rate * 100 if err_rate and err_rate > 0 else None
    )

    sev = _severity_label(severity)
    dur = {
        "CRITICAL": "Until circuit breaker + service restart applied",
        "HIGH":     "Until root-cause fix is deployed",
        "MEDIUM":   "Until short-term remediation is in place",
        "LOW":      "Self-resolved or minor user impact",
    }.get(sev, "Until resolution")

    users = {
        "CRITICAL": "All users of affected service(s)",
        "HIGH":     "Majority of users of affected service(s)",
        "MEDIUM":   "Subset of users experiencing degraded experience",
        "LOW":      "Minimal user impact",
    }.get(sev, "Unknown")

    return ImpactSummary(
        affected_services      = affected or [service_name or "backend"],
        error_rate_change_pct  = round(err_rate_change, 1) if err_rate_change else None,
        latency_change_pct     = round(lat_spike, 1) if lat_spike else None,
        throughput_change_pct  = round(tput_drop, 1) if tput_drop else None,
        cpu_change_pct         = round(cpu_spike, 1) if cpu_spike else None,
        memory_change_pct      = round(mem_spike, 1) if mem_spike else None,
        estimated_duration     = dur,
        severity               = sev,
        user_facing            = True,
        estimated_users_affected = users,
    )


# ── recommendation assembly ───────────────────────────────────────────────────

def _build_recs(
    rec_result: dict[str, Any],
    flat_recs:  list[dict[str, Any]],
) -> tuple[list[RecommendationEntry], list[RecommendationEntry], list[RecommendationEntry]]:
    def _parse(items: list[dict]) -> list[RecommendationEntry]:
        result: list[RecommendationEntry] = []
        for r in items:
            try:
                result.append(RecommendationEntry(
                    category         = r.get("category", "SHORT_TERM"),
                    priority         = r.get("priority", "MEDIUM"),
                    title            = _str(r.get("title", "")),
                    description      = _str(r.get("description", "")),
                    action_items     = _list(r.get("action_items")),
                    estimated_effort = _str(r.get("estimated_effort", "hours")),
                    confidence       = float(r.get("confidence", 0.80)),
                    impact_score     = float(r.get("impact_score", 0.70)),
                ))
            except Exception:  # noqa: BLE001
                continue
        return result

    if rec_result:
        imm = _parse(_list(rec_result.get("immediate")))
        st  = _parse(_list(rec_result.get("short_term")))
        lt  = _parse(_list(rec_result.get("long_term")))
    else:
        # Partition flat list by category or priority
        imm, st, lt = [], [], []
        for r in flat_recs:
            cat = r.get("category", "")
            pri = r.get("priority", "MEDIUM")
            entry = _parse([r])
            if not entry:
                continue
            if cat == "IMMEDIATE" or (not cat and pri == "CRITICAL"):
                imm.extend(entry)
            elif cat == "LONG_TERM":
                lt.extend(entry)
            else:
                st.extend(entry)

    return imm, st, lt


# ── executive summary ─────────────────────────────────────────────────────────

def _build_executive_summary(
    title:            str,
    severity:         str,
    incident_type:    str,
    affected:         list[str],
    root_cause:       str,
    confidence:       int,
    log_summary:      str,
    metrics_summary:  str,
    agent_count:      int,
    finding_count:    int,
) -> str:
    affected_str = ", ".join(affected[:3]) or "the affected service"
    sev = _severity_label(severity)
    ic  = incident_type or "service degradation"

    para1 = (
        f"A **{sev}** severity incident classified as '{ic}' was detected affecting "
        f"**{affected_str}**. The automated investigation workflow analysed signals from "
        f"{finding_count} agent findings across {agent_count} analysis stages."
    )

    para2 = ""
    if log_summary:
        para2 += log_summary.rstrip(". ") + ". "
    if metrics_summary:
        para2 += metrics_summary.rstrip(". ") + "."

    para3 = (
        f"Root cause analysis identified **{root_cause[:120]}{'…' if len(root_cause) > 120 else ''}** "
        f"as the primary cause with **{confidence}% confidence**. "
        f"A prioritised 3-tier remediation plan has been generated: "
        f"immediate actions (< 30 min), short-term stabilisation (hours–days), "
        f"and long-term prevention (days–weeks)."
    )

    return "\n\n".join(p for p in [para1, para2, para3] if p.strip())


# ── main builder ──────────────────────────────────────────────────────────────

class ReportBuilder:
    """
    Assembles a complete ``RcaReport`` from investigation state dicts.

    Usage::

        builder = ReportBuilder()
        report  = builder.build(state)
        md      = report.to_markdown()
        pdf     = report.to_pdf_bytes()
    """

    def build(self, state: dict[str, Any]) -> RcaReport:
        now_str = datetime.now(timezone.utc).isoformat()

        # ── unpack state ───────────────────────────────────────────────────────
        title             = _str(state.get("incident_title", "Untitled Incident"))
        severity          = _str(state.get("severity", "HIGH"))
        service_name      = _str(state.get("service_name", ""))
        inv_id            = _str(state.get("investigation_id", ""))
        inc_id            = _str(state.get("incident_id", ""))

        incident_analysis = _dict(state.get("incident_analysis"))
        log_analysis      = _dict(state.get("log_analysis"))
        metrics_analysis  = _dict(state.get("metrics_analysis"))
        root_cause        = _dict(state.get("root_cause_analysis"))
        rec_result        = _dict(state.get("recommendation_result"))
        flat_recs         = _list(state.get("recommendations"))
        findings          = _list(state.get("findings"))

        # ── derived fields ─────────────────────────────────────────────────────
        incident_type = incident_analysis.get("incident_type", "")
        affected_components = _list(incident_analysis.get("affected_components"))
        rc_text       = _str(root_cause.get("rootCause") or root_cause.get("root_cause")
                             or root_cause.get("primary_cause"), "Under investigation.")
        rc_confidence = int(root_cause.get("confidence") or root_cause.get("confidence_score") or 0)
        scenario      = _str(root_cause.get("scenario") or rec_result.get("scenario"), "service_degradation")
        alt_hyp       = _list(root_cause.get("alternative_hypotheses"))
        factors       = _list(root_cause.get("contributing_factors"))
        agents_ran    = list({f.get("agent_name", "") for f in findings if f.get("agent_name")})
        log_summary   = _str(log_analysis.get("summary"))
        met_summary   = _str(metrics_analysis.get("summary"))

        # ── prevention measures ────────────────────────────────────────────────
        prevention = [
            "Resolve all CRITICAL and HIGH priority recommendations within 24–72 hours.",
            "Schedule a blameless post-mortem within 48 hours of incident resolution.",
            "Add automated regression test for this failure mode to the CI pipeline.",
            "Update the on-call runbook to include this failure scenario and remediation steps.",
            "Track all remediation items in the incident management system with owner and due date.",
            "Verify fixes in a staging environment with production-like load before deploying.",
            "Review monitoring coverage — add missing alerts identified during this incident.",
        ]

        # ── assemble impact ────────────────────────────────────────────────────
        impact = _build_impact(severity, service_name, log_analysis, metrics_analysis, root_cause)
        affected = impact.affected_services

        # ── executive summary ──────────────────────────────────────────────────
        exec_summary = _build_executive_summary(
            title, severity, incident_type, affected,
            rc_text, rc_confidence, log_summary, met_summary,
            len(agents_ran), len(findings),
        )

        # ── timeline ───────────────────────────────────────────────────────────
        timeline = _build_timeline(log_analysis, metrics_analysis, root_cause, findings, now_str)

        # ── evidence ───────────────────────────────────────────────────────────
        evidence = _build_evidence(root_cause, log_analysis, metrics_analysis)

        # ── recommendations ────────────────────────────────────────────────────
        imm, st, lt = _build_recs(rec_result, flat_recs)

        return RcaReport(
            investigation_id       = inv_id,
            incident_id            = inc_id,
            generated_at           = now_str,
            title                  = f"RCA Report: {title}",
            severity               = _severity_label(severity),
            scenario               = scenario,
            confidence             = rc_confidence,
            executive_summary      = exec_summary,
            timeline               = timeline,
            root_cause             = rc_text,
            contributing_factors   = factors,
            alternative_hypotheses = alt_hyp,
            evidence               = evidence,
            impact                 = impact,
            immediate_recs         = imm,
            short_term_recs        = st,
            long_term_recs         = lt,
            prevention_measures    = prevention,
        )
