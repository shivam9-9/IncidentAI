"""
Markdown Renderer
─────────────────
Renders an ``RcaReport`` as GitHub-Flavoured Markdown (GFM).

Sections rendered:
  1. Header & metadata
  2. Executive Summary
  3. Timeline (GFM table)
  4. Root Cause (hypothesis + contributing factors + alt hypotheses table)
  5. Evidence (GFM table)
  6. Impact (metric diff table)
  7. Recommendations (3 collapsible subsections with action-item code blocks)
  8. Prevention Measures
  9. Footer
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.agents.report.types import RcaReport, RecommendationEntry

# ── severity helpers ──────────────────────────────────────────────────────────

_SEV_BADGE: dict[str, str] = {
    "CRITICAL": "🔴",
    "HIGH":     "🟠",
    "MEDIUM":   "🟡",
    "LOW":      "🟢",
}

_CAT_HEADER: dict[str, str] = {
    "IMMEDIATE":  "🚨 Immediate Actions (< 30 minutes)",
    "SHORT_TERM": "⚠️ Short-Term Actions (hours to 2 days)",
    "LONG_TERM":  "📋 Long-Term Actions (days to weeks)",
}

_SOURCE_ICON: dict[str, str] = {
    "LOG":         "📋",
    "METRICS":     "📈",
    "INCIDENT":    "🎫",
    "CORRELATION": "🔗",
    "DETECTION":   "🔍",
    "RESOLUTION":  "✅",
    "SYSTEM":      "⚙️",
}


def _badge(sev: str) -> str:
    return _SEV_BADGE.get(sev.upper(), "⚪")


def _tbl_row(*cells: str) -> str:
    return "| " + " | ".join(cells) + " |"


def _tbl_sep(*widths: int) -> str:
    return "| " + " | ".join("-" * max(w, 3) for w in widths) + " |"


def _pct(v: float | None, *, positive_bad: bool = True) -> str:
    """Format a change-pct with ↑/↓ arrow and optional severity colour."""
    if v is None:
        return "—"
    sign = "↑" if v > 0 else "↓"
    label = f"{sign} {abs(v):.1f}%"
    if positive_bad:
        return f"**{label}**" if abs(v) >= 100 else label
    else:
        return f"**{label}**" if abs(v) >= 50 else label


# ── section builders ──────────────────────────────────────────────────────────

def _header(report: "RcaReport") -> str:
    ts = report.generated_at[:19].replace("T", " ") + " UTC"
    return "\n".join([
        f"# {report.title}",
        "",
        f"| | |",
        f"|---|---|",
        f"| **Report ID** | `{report.report_id}` |",
        f"| **Severity** | {_badge(report.severity)} **{report.severity}** |",
        f"| **Scenario** | `{report.scenario}` |",
        f"| **RCA Confidence** | **{report.confidence}%** |",
        f"| **Investigation ID** | `{report.investigation_id or 'N/A'}` |",
        f"| **Generated** | {ts} |",
        "",
        "---",
    ])


def _executive_summary(report: "RcaReport") -> str:
    return "\n".join([
        "## Executive Summary",
        "",
        report.executive_summary,
        "",
        "---",
    ])


def _timeline(report: "RcaReport") -> str:
    if not report.timeline:
        return ""
    lines = [
        "## Timeline",
        "",
        _tbl_row("Time", "Event", "Source", "Severity"),
        _tbl_sep(20, 60, 12, 10),
    ]
    for ev in report.timeline:
        icon = _source_icon = _SOURCE_ICON.get(ev.source, "•")
        ts   = ev.relative_ts or ev.timestamp[:19] if len(ev.timestamp) >= 10 else ev.timestamp
        lines.append(_tbl_row(
            ts,
            ev.event[:80],
            f"{icon} {ev.source}",
            f"{_badge(ev.severity)} {ev.severity}",
        ))
    lines += ["", "---"]
    return "\n".join(lines)


def _root_cause(report: "RcaReport") -> str:
    lines = [
        "## Root Cause Analysis",
        "",
        f"> **Primary Cause** (Confidence: **{report.confidence}%**)",
        ">",
        f"> {report.root_cause}",
        "",
    ]

    if report.contributing_factors:
        lines += ["### Contributing Factors", ""]
        for i, f in enumerate(report.contributing_factors, 1):
            lines.append(f"{i}. {f}")
        lines.append("")

    if report.alternative_hypotheses:
        lines += ["### Alternative Hypotheses", ""]
        lines += [
            _tbl_row("Hypothesis", "Confidence"),
            _tbl_sep(50, 12),
        ]
        for h in report.alternative_hypotheses:
            name = h.get("hypothesis") or h.get("root_cause", "Unknown")[:60]
            conf = h.get("confidence", 0)
            conf_str = f"{conf}%" if isinstance(conf, int) else f"{conf:.0f}%"
            lines.append(_tbl_row(name, conf_str))
        lines.append("")

    lines.append("---")
    return "\n".join(lines)


def _evidence(report: "RcaReport") -> str:
    if not report.evidence:
        return ""
    lines = [
        "## Evidence",
        "",
        _tbl_row("Source", "Type", "Severity", "Summary", "Weight"),
        _tbl_sep(12, 20, 10, 60, 8),
    ]
    for e in report.evidence:
        icon = _SOURCE_ICON.get(e.source, "•")
        lines.append(_tbl_row(
            f"{icon} {e.source}",
            f"`{e.type}`",
            f"{_badge(e.severity)} {e.severity}",
            e.summary[:80],
            f"{e.weight:.2f}",
        ))
    lines += ["", "---"]
    return "\n".join(lines)


def _impact(report: "RcaReport") -> str:
    imp = report.impact
    lines = [
        "## Impact Assessment",
        "",
        f"**Severity:** {_badge(imp.severity)} {imp.severity}  ",
        f"**User Facing:** {'Yes' if imp.user_facing else 'No'}  ",
        f"**Estimated Users Affected:** {imp.estimated_users_affected}  ",
        f"**Estimated Duration:** {imp.estimated_duration}  ",
        "",
        "### Affected Services",
        "",
    ]
    for svc in imp.affected_services:
        lines.append(f"- `{svc}`")
    lines.append("")

    lines += [
        "### Metric Deltas",
        "",
        _tbl_row("Metric", "Change from Baseline", "Direction"),
        _tbl_sep(25, 25, 12),
    ]
    metrics_data = [
        ("Error Rate",   imp.error_rate_change_pct,  True),
        ("Latency",      imp.latency_change_pct,     True),
        ("Throughput",   imp.throughput_change_pct,  False),
        ("CPU Usage",    imp.cpu_change_pct,         True),
        ("Memory Usage", imp.memory_change_pct,      True),
    ]
    for label, val, positive_bad in metrics_data:
        if val is not None:
            direction = ("▲ Increased" if val > 0 else "▼ Decreased")
            lines.append(_tbl_row(label, _pct(val, positive_bad=positive_bad), direction))

    lines += ["", "---"]
    return "\n".join(lines)


def _recommendations(report: "RcaReport") -> str:
    lines = ["## Recommendations", ""]

    tiers = [
        ("IMMEDIATE",  report.immediate_recs),
        ("SHORT_TERM", report.short_term_recs),
        ("LONG_TERM",  report.long_term_recs),
    ]
    for cat, recs in tiers:
        if not recs:
            continue
        heading = _CAT_HEADER.get(cat, cat)
        lines += [f"### {heading}", ""]

        for i, rec in enumerate(recs, 1):
            badge  = _badge(rec.priority)
            conf   = f"{rec.confidence:.0%}"
            score  = f"{rec.impact_score:.2f}"
            lines += [
                f"#### {i}. {badge} {rec.title}",
                "",
                f"**Priority:** {rec.priority} &nbsp; **Confidence:** {conf} &nbsp; **Impact Score:** {score}  ",
                f"**Effort:** {rec.estimated_effort}  ",
                "",
                rec.description,
                "",
                "**Action Items:**",
                "",
            ]
            if rec.action_items:
                # Commands go in code blocks, prose as bullets
                for step in rec.action_items:
                    if any(step.strip().startswith(cmd) for cmd in
                           ("kubectl", "docker", "helm", "aws", "az", "gcloud",
                            "find", "grep", "Set ", "jcmd", "SELECT", "npm", "mvn",
                            "psql", "redis", "ssh", "scp")):
                        lines.append(f"```bash\n{step}\n```")
                    else:
                        lines.append(f"- {step}")
                lines.append("")

            if rec.rationale if hasattr(rec, 'rationale') else False:
                lines += [f"> 💡 *Rationale: {rec.rationale}*", ""]

        lines.append("")

    lines.append("---")
    return "\n".join(lines)


def _prevention(report: "RcaReport") -> str:
    if not report.prevention_measures:
        return ""
    lines = ["## Prevention Measures", ""]
    for i, m in enumerate(report.prevention_measures, 1):
        lines.append(f"{i}. {m}")
    lines += ["", "---"]
    return "\n".join(lines)


def _footer(report: "RcaReport") -> str:
    return "\n".join([
        "",
        f"*This report was automatically generated by **IncidentAI** on "
        f"{report.generated_at[:10]}.*  ",
        f"*Investigation ID: `{report.investigation_id or 'N/A'}` · "
        f"Report ID: `{report.report_id}`*",
    ])


# ── renderer ──────────────────────────────────────────────────────────────────

class MarkdownRenderer:
    """Renders an ``RcaReport`` to a GitHub-Flavoured Markdown string."""

    def render(self, report: "RcaReport") -> str:
        sections = [
            _header(report),
            _executive_summary(report),
            _timeline(report),
            _root_cause(report),
            _evidence(report),
            _impact(report),
            _recommendations(report),
            _prevention(report),
            _footer(report),
        ]
        return "\n\n".join(s for s in sections if s.strip())
