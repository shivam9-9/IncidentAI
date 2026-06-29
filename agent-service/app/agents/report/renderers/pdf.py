"""
PDF Renderer (reportlab)
────────────────────────
Renders an ``RcaReport`` as a professional PDF using reportlab.

Design
------
• A4 page size, 72-point margins.
• Colour-coded severity indicators: CRITICAL=red, HIGH=orange, MEDIUM=yellow, LOW=green.
• Six sections: Executive Summary, Timeline, Root Cause, Evidence, Impact,
  Recommendations, Prevention Measures.
• Tables for structured data (evidence, timeline, recommendations).
• Bold headings, normal body text, monospaced font for action items / commands.
• Auto-pagination with header (title bar) and footer (page number).

Graceful fallback
-----------------
If reportlab is not installed, ``PdfRenderer.render()`` returns an empty
``bytes`` object rather than raising — callers can fall back to Markdown.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.agents.report.types import RcaReport, RecommendationEntry

# ── colour palette ─────────────────────────────────────────────────────────────

_BRAND_BLUE   = (0.09, 0.35, 0.66)   # IncidentAI brand
_BRAND_DARK   = (0.13, 0.13, 0.18)
_CRITICAL_RED = (0.86, 0.12, 0.12)
_HIGH_ORANGE  = (0.93, 0.55, 0.10)
_MEDIUM_AMBER = (0.85, 0.70, 0.00)
_LOW_GREEN    = (0.20, 0.65, 0.30)
_GREY_LIGHT   = (0.93, 0.93, 0.95)
_GREY_MED     = (0.75, 0.75, 0.80)
_WHITE        = (1.00, 1.00, 1.00)
_BLACK        = (0.00, 0.00, 0.00)

_SEV_COLOUR: dict[str, tuple] = {
    "CRITICAL": _CRITICAL_RED,
    "HIGH":     _HIGH_ORANGE,
    "MEDIUM":   _MEDIUM_AMBER,
    "LOW":      _LOW_GREEN,
}

_CAT_LABEL: dict[str, str] = {
    "IMMEDIATE":  "Immediate Actions (< 30 min)",
    "SHORT_TERM": "Short-Term Actions (hours – 2 days)",
    "LONG_TERM":  "Long-Term Actions (days – weeks)",
}


def _sev_colour(sev: str) -> tuple:
    return _SEV_COLOUR.get(sev.upper(), _GREY_MED)


# ── PDF renderer ──────────────────────────────────────────────────────────────

class PdfRenderer:
    """Renders an ``RcaReport`` to PDF bytes using reportlab."""

    def render(self, report: "RcaReport") -> bytes:
        try:
            from reportlab.lib import colors
            from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
            from reportlab.lib.units import cm, mm
            from reportlab.platypus import (
                HRFlowable,
                KeepTogether,
                PageBreak,
                Paragraph,
                SimpleDocTemplate,
                Spacer,
                Table,
                TableStyle,
            )
            from reportlab.platypus.flowables import HRFlowable

        except ImportError:
            return b""

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=2.0 * cm,
            rightMargin=2.0 * cm,
            topMargin=2.5 * cm,
            bottomMargin=2.0 * cm,
            title=report.title,
            author="IncidentAI",
            subject=f"RCA Report — {report.scenario}",
        )

        # ── styles ─────────────────────────────────────────────────────────────
        base = getSampleStyleSheet()
        W = A4[0] - 4 * cm  # usable width

        def _style(name: str, **kw) -> ParagraphStyle:
            parent = base.get("Normal")
            return ParagraphStyle(name, parent=parent, **kw)

        H1   = _style("H1",   fontSize=18, leading=22, textColor=colors.Color(*_BRAND_DARK),
                      spaceAfter=6, fontName="Helvetica-Bold")
        H2   = _style("H2",   fontSize=13, leading=16, textColor=colors.Color(*_BRAND_BLUE),
                      spaceAfter=4, spaceBefore=12, fontName="Helvetica-Bold")
        H3   = _style("H3",   fontSize=11, leading=14, textColor=colors.Color(*_BRAND_DARK),
                      spaceAfter=3, spaceBefore=8,  fontName="Helvetica-Bold")
        BODY = _style("BODY", fontSize=9,  leading=13, textColor=colors.black, spaceAfter=3)
        META = _style("META", fontSize=8,  leading=12, textColor=colors.Color(*_GREY_MED))
        CODE = _style("CODE", fontSize=8,  leading=11, fontName="Courier",
                      backColor=colors.Color(*_GREY_LIGHT), borderPadding=4, spaceAfter=2)
        QUOTE = _style("QUOTE", fontSize=9, leading=13, leftIndent=12,
                       borderPadding=(2, 0, 2, 6),
                       textColor=colors.Color(0.2, 0.2, 0.4),
                       borderColor=colors.Color(*_BRAND_BLUE),
                       borderWidth=2, borderRadius=None)

        # ── table helper ───────────────────────────────────────────────────────
        def _hdr_row(*cells: str) -> list:
            return [Paragraph(f"<b>{c}</b>", META) for c in cells]

        def _body_row(*cells: str) -> list:
            return [Paragraph(c, META) for c in cells]

        def _tbl(data: list[list], col_widths: list[float]) -> Table:
            t = Table(data, colWidths=[w * cm for w in col_widths], repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND",   (0, 0), (-1, 0), colors.Color(*_BRAND_BLUE)),
                ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
                ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE",     (0, 0), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.Color(*_GREY_LIGHT), colors.white]),
                ("GRID",         (0, 0), (-1, -1), 0.5, colors.Color(*_GREY_MED)),
                ("VALIGN",       (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING",  (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING",   (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            return t

        def _sev_chip(sev: str) -> str:
            col = {
                "CRITICAL": "cc1f1f", "HIGH": "ed8c1a",
                "MEDIUM": "d4b000", "LOW": "33a64c",
            }.get(sev.upper(), "888888")
            return f'<font color="#{col}"><b>{sev}</b></font>'

        # ── story assembly ─────────────────────────────────────────────────────
        story: list[Any] = []

        # Title banner
        banner_data = [[Paragraph(
            f'<font color="white"><b>{report.title}</b></font>', H1
        )]]
        banner = Table(banner_data, colWidths=[W])
        banner.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.Color(*_BRAND_BLUE)),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(banner)
        story.append(Spacer(1, 0.3 * cm))

        # Metadata grid
        sev_c = _sev_chip(report.severity)
        ts    = report.generated_at[:19].replace("T", " ") + " UTC"
        meta_data = [
            [Paragraph("<b>Severity</b>", META),      Paragraph(sev_c, BODY),
             Paragraph("<b>Confidence</b>", META),    Paragraph(f"<b>{report.confidence}%</b>", BODY)],
            [Paragraph("<b>Scenario</b>", META),      Paragraph(report.scenario, META),
             Paragraph("<b>Report ID</b>", META),     Paragraph(report.report_id, META)],
            [Paragraph("<b>Generated</b>", META),     Paragraph(ts, META),
             Paragraph("<b>Investigation</b>", META), Paragraph(report.investigation_id or "N/A", META)],
        ]
        meta_tbl = Table(meta_data, colWidths=[2.5*cm, 4*cm, 2.5*cm, 4*cm])
        meta_tbl.setStyle(TableStyle([
            ("FONTSIZE",      (0, 0), (-1, -1), 8),
            ("TOPPADDING",    (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING",   (0, 0), (-1, -1), 3),
        ]))
        story.append(meta_tbl)
        story.append(HRFlowable(width="100%", thickness=1, color=colors.Color(*_BRAND_BLUE)))
        story.append(Spacer(1, 0.3 * cm))

        # ── 1. Executive Summary ───────────────────────────────────────────────
        story.append(Paragraph("1. Executive Summary", H2))
        for para in report.executive_summary.split("\n\n"):
            clean = para.replace("**", "").strip()
            if clean:
                story.append(Paragraph(clean, BODY))
        story.append(Spacer(1, 0.3 * cm))

        # ── 2. Timeline ────────────────────────────────────────────────────────
        if report.timeline:
            story.append(Paragraph("2. Timeline", H2))
            tl_data = [_hdr_row("Time / Relative", "Event", "Source", "Sev")]
            for ev in report.timeline[:15]:
                ts_cell = ev.relative_ts or ev.timestamp[:16]
                tl_data.append([
                    Paragraph(ts_cell, META),
                    Paragraph(ev.event[:90], META),
                    Paragraph(ev.source, META),
                    Paragraph(_sev_chip(ev.severity), META),
                ])
            story.append(_tbl(tl_data, [3.5, 7.5, 2.0, 2.0]))
            story.append(Spacer(1, 0.3 * cm))

        # ── 3. Root Cause ──────────────────────────────────────────────────────
        story.append(Paragraph("3. Root Cause Analysis", H2))
        story.append(Paragraph(
            f"<b>Primary Cause</b> (Confidence: {report.confidence}%)", H3
        ))
        story.append(Paragraph(report.root_cause, BODY))

        if report.contributing_factors:
            story.append(Paragraph("Contributing Factors", H3))
            for i, f in enumerate(report.contributing_factors, 1):
                story.append(Paragraph(f"{i}. {f}", BODY))

        if report.alternative_hypotheses:
            story.append(Paragraph("Alternative Hypotheses", H3))
            alt_data = [_hdr_row("Hypothesis", "Confidence")]
            for h in report.alternative_hypotheses[:3]:
                name = (h.get("hypothesis") or h.get("root_cause", ""))[:80]
                conf = h.get("confidence", 0)
                cf   = f"{conf}%" if isinstance(conf, int) else f"{conf:.0f}%"
                alt_data.append(_body_row(name, cf))
            story.append(_tbl(alt_data, [11.5, 2.0]))

        story.append(Spacer(1, 0.3 * cm))

        # ── 4. Evidence ────────────────────────────────────────────────────────
        if report.evidence:
            story.append(Paragraph("4. Evidence", H2))
            ev_data = [_hdr_row("Source", "Type", "Severity", "Summary", "Wt")]
            for e in report.evidence[:10]:
                ev_data.append([
                    Paragraph(e.source, META),
                    Paragraph(e.type, META),
                    Paragraph(_sev_chip(e.severity), META),
                    Paragraph(e.summary[:100], META),
                    Paragraph(f"{e.weight:.2f}", META),
                ])
            story.append(_tbl(ev_data, [2.0, 2.5, 2.0, 6.5, 1.0]))
            story.append(Spacer(1, 0.3 * cm))

        # ── 5. Impact ─────────────────────────────────────────────────────────
        story.append(Paragraph("5. Impact Assessment", H2))
        imp = report.impact
        story.append(Paragraph(
            f"<b>Severity:</b> {_sev_chip(imp.severity)} &nbsp;&nbsp; "
            f"<b>User Facing:</b> {'Yes' if imp.user_facing else 'No'} &nbsp;&nbsp; "
            f"<b>Estimated Duration:</b> {imp.estimated_duration}", BODY
        ))
        story.append(Paragraph(
            f"<b>Estimated Users Affected:</b> {imp.estimated_users_affected}", BODY
        ))
        story.append(Paragraph(
            f"<b>Affected Services:</b> {', '.join(imp.affected_services)}", BODY
        ))

        metric_rows = []
        pairs = [
            ("Error Rate",   imp.error_rate_change_pct,  True),
            ("Latency",      imp.latency_change_pct,     True),
            ("Throughput",   imp.throughput_change_pct,  False),
            ("CPU Usage",    imp.cpu_change_pct,         True),
            ("Memory Usage", imp.memory_change_pct,      True),
        ]
        for label, val, pb in pairs:
            if val is not None:
                dir_str = "↑ Increased" if val > 0 else "↓ Decreased"
                pct_str = f"{val:+.1f}%"
                metric_rows.append(_body_row(label, pct_str, dir_str))

        if metric_rows:
            imp_data = [_hdr_row("Metric", "Change", "Direction"), *metric_rows]
            story.append(_tbl(imp_data, [4.5, 3.0, 6.0]))

        story.append(Spacer(1, 0.3 * cm))

        # ── 6. Recommendations ────────────────────────────────────────────────
        story.append(Paragraph("6. Recommendations", H2))

        tier_list = [
            ("IMMEDIATE",  report.immediate_recs),
            ("SHORT_TERM", report.short_term_recs),
            ("LONG_TERM",  report.long_term_recs),
        ]
        for cat, recs in tier_list:
            if not recs:
                continue
            story.append(Paragraph(_CAT_LABEL.get(cat, cat), H3))
            for i, rec in enumerate(recs, 1):
                sev_html = _sev_chip(rec.priority)
                story.append(KeepTogether([
                    Paragraph(
                        f"{i}. {sev_html} {rec.title} "
                        f"<font size='8' color='#666666'>"
                        f"(conf: {rec.confidence:.0%} | effort: {rec.estimated_effort})</font>",
                        H3
                    ),
                    Paragraph(rec.description, BODY),
                ]))
                for step in rec.action_items[:6]:
                    story.append(Paragraph(f"• {step}", CODE))
                story.append(Spacer(1, 0.15 * cm))

        story.append(Spacer(1, 0.3 * cm))

        # ── 7. Prevention Measures ─────────────────────────────────────────────
        if report.prevention_measures:
            story.append(Paragraph("7. Prevention Measures", H2))
            for i, m in enumerate(report.prevention_measures, 1):
                story.append(Paragraph(f"{i}. {m}", BODY))
            story.append(Spacer(1, 0.3 * cm))

        # ── Footer ─────────────────────────────────────────────────────────────
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.Color(*_GREY_MED)))
        story.append(Paragraph(
            f"Generated by <b>IncidentAI</b> · Report ID: {report.report_id} · "
            f"{report.generated_at[:10]}",
            _style("Footer", fontSize=7, textColor=colors.Color(*_GREY_MED), alignment=TA_CENTER),
        ))

        # ── build PDF ──────────────────────────────────────────────────────────
        def _on_page(canvas: Any, doc: Any) -> None:
            canvas.saveState()
            # Page number
            canvas.setFont("Helvetica", 7)
            canvas.setFillColorRGB(*_GREY_MED)
            canvas.drawRightString(
                A4[0] - 2 * cm,
                1.2 * cm,
                f"Page {doc.page}",
            )
            canvas.restoreState()

        doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
        return buf.getvalue()
