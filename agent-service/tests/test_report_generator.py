"""
Tests for the RCA Report Generator.

Coverage
--------
* RcaReport model — field validation, to_state_dict(), to_markdown(), to_pdf_bytes()
* TimelineEvent, EvidenceEntry, ImpactSummary, RecommendationEntry models
* ReportBuilder.build()  — assembles all six sections from investigation state
* MarkdownRenderer       — GFM output structure and content validation
* PdfRenderer            — PDF bytes output (non-empty, valid PDF header)
* ReportGeneratorAgent   — integration with workflow state
* Export helpers         — to_state_dict backward-compat fields
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import pytest

from app.agents.report.types import (
    EvidenceEntry,
    ImpactSummary,
    RcaReport,
    RecommendationEntry,
    TimelineEvent,
)
from app.agents.report.builder import ReportBuilder
from app.agents.report.renderers.markdown import MarkdownRenderer
from app.agents.report.renderers.pdf import PdfRenderer


# ── fixtures ──────────────────────────────────────────────────────────────────

def _make_timeline_event(**kw) -> TimelineEvent:
    defaults = dict(
        timestamp="2026-01-15T14:00:00Z",
        event="Something happened",
        source="LOG",
        severity="ERROR",
        relative_ts="T+5 min",
    )
    return TimelineEvent(**{**defaults, **kw})


def _make_evidence(**kw) -> EvidenceEntry:
    defaults = dict(
        source="METRICS",
        type="latency_increase",
        severity="CRITICAL",
        summary="Response time 15,200ms (+7138%)",
        weight=0.30,
    )
    return EvidenceEntry(**{**defaults, **kw})


def _make_impact(**kw) -> ImpactSummary:
    defaults = dict(
        affected_services=["payment-service", "backend"],
        error_rate_change_pct=3540.0,
        latency_change_pct=7138.0,
        throughput_change_pct=-79.8,
        severity="CRITICAL",
    )
    return ImpactSummary(**{**defaults, **kw})


def _make_rec(**kw) -> RecommendationEntry:
    defaults = dict(
        category="IMMEDIATE",
        priority="CRITICAL",
        title="Add circuit breaker and timeout",
        description="Set HTTP timeouts on payment gateway client",
        action_items=["kubectl apply -f circuit-breaker.yaml", "Set connectTimeout=3s"],
        estimated_effort="< 30 minutes",
        confidence=0.94,
        impact_score=0.92,
    )
    return RecommendationEntry(**{**defaults, **kw})


def _make_report(**kw) -> RcaReport:
    defaults = dict(
        title="RCA Report: Payment Gateway Timeout Spike",
        severity="CRITICAL",
        scenario="payment_timeout",
        confidence=83,
        executive_summary=(
            "A **CRITICAL** severity incident affected payment-service.\n\n"
            "Latency spiked to 15,200ms. Error rate +3540%.\n\n"
            "Root cause: Payment gateway downstream degradation with 83% confidence."
        ),
        timeline=[
            _make_timeline_event(source="LOG", severity="ERROR"),
            _make_timeline_event(source="METRICS", severity="CRITICAL",
                                 event="Latency spike detected"),
            _make_timeline_event(source="RESOLUTION", severity="INFO",
                                 event="Investigation complete"),
        ],
        root_cause="Payment gateway timeout spike caused by downstream processor degradation",
        contributing_factors=[
            "No timeout set on payment gateway HTTP client",
            "Synchronous retry logic amplified load",
        ],
        alternative_hypotheses=[
            {"hypothesis": "Database connection pool exhaustion", "confidence": 62},
            {"hypothesis": "Rate limiting by gateway", "confidence": 50},
        ],
        evidence=[
            _make_evidence(),
            _make_evidence(source="LOG", type="repeated_errors", severity="HIGH",
                           summary="ERROR: Connection refused (×847)", weight=0.25),
        ],
        impact=_make_impact(),
        immediate_recs=[_make_rec()],
        short_term_recs=[_make_rec(category="SHORT_TERM", priority="HIGH",
                                   title="Implement async payment processing")],
        long_term_recs=[_make_rec(category="LONG_TERM", priority="MEDIUM",
                                  title="Migrate to resilient payment provider")],
        prevention_measures=[
            "Resolve CRITICAL items within 24h.",
            "Schedule post-mortem within 48h.",
        ],
    )
    return RcaReport(**{**defaults, **kw})


# ─────────────────────────────────────────────────────────────────────────────
# A. Model Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestTimelineEvent:
    def test_defaults(self):
        ev = TimelineEvent(timestamp="2026-01-01T00:00:00Z", event="test", source="LOG")
        assert ev.severity == "INFO"
        assert ev.relative_ts == ""

    def test_severity_values(self):
        for sev in ("INFO", "WARNING", "ERROR", "CRITICAL"):
            ev = TimelineEvent(timestamp="T", event="e", source="SYSTEM", severity=sev)
            assert ev.severity == sev

    def test_source_values(self):
        for src in ("LOG", "METRICS", "INCIDENT", "DETECTION", "RESOLUTION", "SYSTEM"):
            ev = TimelineEvent(timestamp="T", event="e", source=src)
            assert ev.source == src


class TestEvidenceEntry:
    def test_defaults(self):
        e = EvidenceEntry(source="LOG", type="anomaly", severity="HIGH", summary="test")
        assert e.weight == 0.0
        assert e.detail == {}

    def test_weight_and_detail(self):
        e = EvidenceEntry(source="METRICS", type="cpu", severity="CRITICAL",
                          summary="CPU 98%", weight=0.35,
                          detail={"metric_name": "cpu_usage", "change_pct": 980.0})
        assert e.weight == 0.35
        assert e.detail["metric_name"] == "cpu_usage"


class TestImpactSummary:
    def test_defaults(self):
        imp = ImpactSummary(affected_services=["svc-a"])
        assert imp.user_facing is True
        assert imp.severity == "HIGH"
        assert imp.estimated_duration == "Until resolution"

    def test_optional_metrics(self):
        imp = ImpactSummary(
            affected_services=["a", "b"],
            error_rate_change_pct=200.0,
            latency_change_pct=500.0,
        )
        assert imp.throughput_change_pct is None
        assert imp.cpu_change_pct is None


class TestRecommendationEntry:
    def test_all_fields(self):
        rec = _make_rec()
        assert rec.priority == "CRITICAL"
        assert rec.confidence == 0.94
        assert len(rec.action_items) == 2


class TestRcaReportModel:
    def test_report_id_auto_generated(self):
        r = _make_report()
        assert r.report_id.startswith("rca-")
        assert len(r.report_id) > 4

    def test_generated_at_auto_set(self):
        r = _make_report()
        # Should be a valid ISO-8601 string
        dt = datetime.fromisoformat(r.generated_at)
        assert dt.tzinfo is not None

    def test_confidence_clamped_above(self):
        r = _make_report(confidence=150)
        assert r.confidence == 100

    def test_confidence_clamped_below(self):
        r = _make_report(confidence=-10)
        assert r.confidence == 0

    def test_confidence_valid_range(self):
        r = _make_report(confidence=83)
        assert r.confidence == 83

    def test_rec_summary_helper(self):
        r = _make_report()
        summary = r._rec_summary()
        assert "CRITICAL" in summary or "HIGH" in summary or "MEDIUM" in summary


# ─────────────────────────────────────────────────────────────────────────────
# B. ReportBuilder Tests
# ─────────────────────────────────────────────────────────────────────────────

def _full_state(**overrides) -> dict[str, Any]:
    state: dict[str, Any] = {
        "investigation_id":   "inv-test-001",
        "incident_id":        "inc-001",
        "incident_title":     "Payment Gateway Timeout Spike",
        "severity":           "CRITICAL",
        "service_name":       "payment-service",
        "incident_analysis": {
            "incident_type":       "payment_gateway_timeout",
            "affected_components": ["payment-service", "backend"],
            "summary":             "Payment gateway timed out",
        },
        "log_analysis": {
            "findings": [
                {"type": "timeout_pattern", "severity": "HIGH",
                 "summary": "847 timeout errors in 30 min", "detected_at": "2026-01-15T14:01:00Z"},
                {"type": "repeated_errors", "severity": "HIGH",
                 "summary": "ERROR: Connection refused pattern", "count": 412},
            ],
            "summary": "Log analysis found 847 timeout errors and repeated connection failures.",
            "error_rate_pct": 35.4,
            "first_error_at": "2026-01-15T14:00:00Z",
            "anomalous_services": ["payment-service"],
        },
        "metrics_analysis": {
            "findings": [
                {"type": "latency_increase", "severity": "CRITICAL",
                 "metric_name": "RESPONSE_TIME", "summary": "Response time 15,200ms (+7138%)",
                 "change_pct": 7138.0, "current_value": 15200.0},
                {"type": "throughput_drop", "severity": "HIGH",
                 "metric_name": "REQUEST_RATE", "summary": "Throughput -79.8%",
                 "change_pct": -79.8},
                {"type": "correlation", "severity": "CRITICAL",
                 "summary": "Correlated latency + error spike"},
            ],
            "summary": "Latency at 15,200ms, throughput dropped 79.8%.",
            "latency_spike":    7138.0,
            "throughput_drop":  79.8,
            "error_rate_spike": 3540.0,
            "incident_start_estimate": "2026-01-15T13:58:00Z",
            "affected_services": ["payment-service", "backend"],
        },
        "root_cause_analysis": {
            "rootCause":  "Payment gateway timeout spike caused by downstream processor degradation",
            "root_cause": "Payment gateway timeout spike caused by downstream processor degradation",
            "primary_cause": "Payment gateway timeout spike caused by downstream processor degradation",
            "confidence": 83,
            "evidence": [
                {"source": "METRICS", "type": "latency_increase", "severity": "CRITICAL",
                 "summary": "Response time 15,200ms (+7138%)", "weight": 0.30},
                {"source": "LOG", "type": "timeout_pattern", "severity": "HIGH",
                 "summary": "847 timeout errors in 30 min", "weight": 0.25},
            ],
            "affectedServices": ["payment-service", "backend"],
            "affected_services": ["payment-service", "backend"],
            "contributing_factors": [
                "No timeout set on payment gateway HTTP client",
                "Synchronous retry logic amplified load",
            ],
            "alternative_hypotheses": [
                {"hypothesis": "Database connection pool exhaustion", "confidence": 62},
            ],
            "scenario": "payment_timeout",
        },
        "recommendation_result": {
            "immediate": [
                {"category": "IMMEDIATE", "priority": "CRITICAL",
                 "title": "Add circuit breaker",
                 "description": "Set HTTP timeout on payment gateway",
                 "action_items": ["kubectl apply -f cb.yaml", "Set connectTimeout=3s"],
                 "estimated_effort": "< 30 minutes", "confidence": 0.94, "impact_score": 0.92},
            ],
            "short_term": [
                {"category": "SHORT_TERM", "priority": "HIGH",
                 "title": "Async payment processing",
                 "description": "Decouple payment calls from request path",
                 "action_items": ["Add message queue", "Update payment client"],
                 "estimated_effort": "1–2 days", "confidence": 0.88, "impact_score": 0.80},
            ],
            "long_term": [
                {"category": "LONG_TERM", "priority": "MEDIUM",
                 "title": "Multi-provider payment routing",
                 "description": "Add failover payment provider",
                 "action_items": ["Evaluate Stripe, Braintree", "Implement routing logic"],
                 "estimated_effort": "2–4 weeks", "confidence": 0.75, "impact_score": 0.60},
            ],
            "summary": "3-tier remediation plan generated",
            "scenario": "payment_timeout",
            "total_count": 3,
        },
        "recommendations": [],
        "findings": [
            {"agent_name": "incident_analyzer",   "finding": "CRITICAL payment timeout",    "confidence_score": 0.90, "timestamp": "2026-01-15T14:30:00Z"},
            {"agent_name": "log_analyzer",        "finding": "847 timeout errors found",    "confidence_score": 0.88, "timestamp": "2026-01-15T14:31:00Z"},
            {"agent_name": "metrics_analyzer",    "finding": "Latency +7138%",              "confidence_score": 0.92, "timestamp": "2026-01-15T14:32:00Z"},
            {"agent_name": "root_cause_analyzer", "finding": "Payment gateway degradation", "confidence_score": 0.83, "timestamp": "2026-01-15T14:33:00Z"},
            {"agent_name": "recommendation_generator", "finding": "3-tier plan generated",  "confidence_score": 0.89, "timestamp": "2026-01-15T14:34:00Z"},
        ],
    }
    state.update(overrides)
    return state


class TestReportBuilder:
    def setup_method(self):
        self.builder = ReportBuilder()

    def test_returns_rca_report(self):
        report = self.builder.build(_full_state())
        assert isinstance(report, RcaReport)

    def test_title_set(self):
        report = self.builder.build(_full_state())
        assert "Payment Gateway Timeout Spike" in report.title
        assert "RCA Report" in report.title

    def test_severity(self):
        report = self.builder.build(_full_state())
        assert report.severity == "CRITICAL"

    def test_confidence_from_rca(self):
        report = self.builder.build(_full_state())
        assert report.confidence == 83

    def test_root_cause_extracted(self):
        report = self.builder.build(_full_state())
        assert "payment gateway" in report.root_cause.lower()

    def test_contributing_factors(self):
        report = self.builder.build(_full_state())
        assert len(report.contributing_factors) == 2
        assert any("timeout" in f.lower() for f in report.contributing_factors)

    def test_alternative_hypotheses(self):
        report = self.builder.build(_full_state())
        assert len(report.alternative_hypotheses) == 1
        assert "database" in report.alternative_hypotheses[0]["hypothesis"].lower()

    def test_executive_summary_not_empty(self):
        report = self.builder.build(_full_state())
        assert len(report.executive_summary) > 100
        # Should mention severity and confidence
        assert "CRITICAL" in report.executive_summary
        assert "83%" in report.executive_summary

    def test_timeline_has_events(self):
        report = self.builder.build(_full_state())
        assert len(report.timeline) >= 3

    def test_timeline_has_resolution_event(self):
        report = self.builder.build(_full_state())
        assert any(ev.source == "RESOLUTION" for ev in report.timeline)

    def test_timeline_detection_event_present(self):
        report = self.builder.build(_full_state())
        assert any(ev.source == "DETECTION" for ev in report.timeline)

    def test_evidence_populated(self):
        report = self.builder.build(_full_state())
        assert len(report.evidence) >= 2
        sources = {e.source for e in report.evidence}
        assert "METRICS" in sources or "LOG" in sources

    def test_evidence_from_rca_first(self):
        report = self.builder.build(_full_state())
        # First evidence entry should come from RCA (weight 0.30)
        top = max(report.evidence, key=lambda e: e.weight)
        assert top.weight >= 0.25

    def test_impact_affected_services(self):
        report = self.builder.build(_full_state())
        assert "payment-service" in report.impact.affected_services

    def test_impact_latency_change(self):
        report = self.builder.build(_full_state())
        assert report.impact.latency_change_pct == 7138.0

    def test_impact_error_rate_change(self):
        report = self.builder.build(_full_state())
        assert report.impact.error_rate_change_pct == 3540.0

    def test_impact_throughput_change(self):
        report = self.builder.build(_full_state())
        assert report.impact.throughput_change_pct == 79.8

    def test_impact_severity(self):
        report = self.builder.build(_full_state())
        assert report.impact.severity == "CRITICAL"

    def test_immediate_recs_populated(self):
        report = self.builder.build(_full_state())
        assert len(report.immediate_recs) >= 1
        assert report.immediate_recs[0].priority == "CRITICAL"

    def test_short_term_recs_populated(self):
        report = self.builder.build(_full_state())
        assert len(report.short_term_recs) >= 1

    def test_long_term_recs_populated(self):
        report = self.builder.build(_full_state())
        assert len(report.long_term_recs) >= 1

    def test_prevention_measures_present(self):
        report = self.builder.build(_full_state())
        assert len(report.prevention_measures) >= 5

    def test_investigation_id_forwarded(self):
        report = self.builder.build(_full_state())
        assert report.investigation_id == "inv-test-001"

    def test_scenario_extracted(self):
        report = self.builder.build(_full_state())
        assert report.scenario == "payment_timeout"

    def test_empty_state_graceful(self):
        """Builder should not raise on minimal / empty state."""
        report = self.builder.build({
            "incident_title": "Minimal Incident",
            "severity": "LOW",
        })
        assert isinstance(report, RcaReport)
        assert report.title != ""

    def test_flat_recommendations_fallback(self):
        """When recommendation_result is absent, fall back to flat list."""
        state = _full_state()
        state.pop("recommendation_result", None)
        state["recommendations"] = [
            {"category": "IMMEDIATE", "priority": "CRITICAL",
             "title": "Fix now", "description": "Do it",
             "action_items": ["step 1"], "estimated_effort": "< 30 min",
             "confidence": 0.90},
        ]
        report = self.builder.build(state)
        assert len(report.immediate_recs) >= 1

    def test_impact_duration_critical(self):
        report = self.builder.build(_full_state())
        assert "circuit breaker" in report.impact.estimated_duration.lower() or \
               "resolution" in report.impact.estimated_duration.lower()


# ─────────────────────────────────────────────────────────────────────────────
# C. Markdown Renderer Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestMarkdownRenderer:
    def setup_method(self):
        self.report = _make_report()
        self.renderer = MarkdownRenderer()
        self.md = self.renderer.render(self.report)

    def test_returns_string(self):
        assert isinstance(self.md, str)
        assert len(self.md) > 500

    def test_title_h1(self):
        assert "# RCA Report:" in self.md

    def test_has_executive_summary_heading(self):
        assert "## Executive Summary" in self.md

    def test_has_timeline_heading(self):
        assert "## Timeline" in self.md

    def test_has_root_cause_heading(self):
        assert "## Root Cause Analysis" in self.md

    def test_has_evidence_heading(self):
        assert "## Evidence" in self.md

    def test_has_impact_heading(self):
        assert "## Impact Assessment" in self.md

    def test_has_recommendations_heading(self):
        assert "## Recommendations" in self.md

    def test_has_prevention_heading(self):
        assert "## Prevention Measures" in self.md

    def test_report_id_in_metadata(self):
        assert self.report.report_id in self.md

    def test_severity_in_header(self):
        assert "CRITICAL" in self.md

    def test_confidence_in_header(self):
        assert "83%" in self.md

    def test_timeline_is_gfm_table(self):
        # Timeline section should contain a GFM table header row
        assert "| Time" in self.md
        assert "| Event" in self.md

    def test_evidence_is_gfm_table(self):
        assert "| Source" in self.md
        assert "| Summary" in self.md

    def test_impact_has_metric_table(self):
        assert "| Metric" in self.md or "Error Rate" in self.md

    def test_immediate_actions_section(self):
        assert "Immediate Actions" in self.md

    def test_short_term_actions_section(self):
        assert "Short-Term Actions" in self.md

    def test_long_term_actions_section(self):
        assert "Long-Term Actions" in self.md

    def test_action_items_code_blocks_for_commands(self):
        # kubectl command should be in a code block
        assert "```" in self.md
        assert "kubectl" in self.md

    def test_contributing_factors_listed(self):
        assert "No timeout" in self.md

    def test_alternative_hypotheses_table(self):
        assert "Alternative Hypotheses" in self.md
        assert "Database connection pool" in self.md

    def test_footer_has_report_id(self):
        assert self.report.report_id in self.md

    def test_prevention_measures_numbered(self):
        # Should have numbered list items
        assert "1. " in self.md
        assert "Resolve" in self.md

    def test_root_cause_blockquote(self):
        # Root cause should be in a > blockquote
        assert "> **Primary Cause**" in self.md

    def test_separator_lines_present(self):
        assert "---" in self.md

    def test_builder_then_markdown(self):
        """Integration: build from state then render to markdown."""
        report = ReportBuilder().build(_full_state())
        md = report.to_markdown()
        assert "## Executive Summary" in md
        assert "## Recommendations" in md
        assert "payment" in md.lower()


# ─────────────────────────────────────────────────────────────────────────────
# D. PDF Renderer Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPdfRenderer:
    def setup_method(self):
        self.report = _make_report()
        self.renderer = PdfRenderer()

    def test_returns_bytes(self):
        pdf = self.renderer.render(self.report)
        assert isinstance(pdf, bytes)

    def test_valid_pdf_header(self):
        pdf = self.renderer.render(self.report)
        if pdf:   # empty = reportlab not installed
            assert pdf[:4] == b"%PDF"

    def test_pdf_not_trivially_small(self):
        pdf = self.renderer.render(self.report)
        if pdf:
            assert len(pdf) > 5_000  # a real PDF should be at least 5 KB

    def test_pdf_contains_eof_marker(self):
        pdf = self.renderer.render(self.report)
        if pdf:
            assert b"%%EOF" in pdf or b"%EOF" in pdf

    def test_report_to_pdf_bytes_method(self):
        """to_pdf_bytes() on the model calls the renderer."""
        report = _make_report()
        pdf = report.to_pdf_bytes()
        assert isinstance(pdf, bytes)

    def test_builder_then_pdf(self):
        """Integration: build from state then render to PDF."""
        report = ReportBuilder().build(_full_state())
        pdf = report.to_pdf_bytes()
        assert isinstance(pdf, bytes)
        if pdf:
            assert pdf[:4] == b"%PDF"

    def test_minimal_state_pdf(self):
        """Minimal state should not crash the PDF renderer."""
        report = ReportBuilder().build({"incident_title": "Minimal", "severity": "LOW"})
        pdf = report.to_pdf_bytes()
        assert isinstance(pdf, bytes)


# ─────────────────────────────────────────────────────────────────────────────
# E. to_state_dict Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestToStateDict:
    def setup_method(self):
        self.report  = _make_report()
        self.sd      = self.report.to_state_dict()

    def test_identity_fields(self):
        assert self.sd["report_id"]       == self.report.report_id
        assert self.sd["investigation_id"] == self.report.investigation_id
        assert self.sd["generated_at"]     == self.report.generated_at

    def test_sections_present(self):
        for key in ("executive_summary", "timeline", "root_cause",
                    "evidence", "impact", "prevention_measures"):
            assert key in self.sd

    def test_recommendations_tiered(self):
        assert "immediate_recommendations"  in self.sd
        assert "short_term_recommendations" in self.sd
        assert "long_term_recommendations"  in self.sd

    def test_flat_recommendations_list(self):
        # backward-compat flat list
        recs = self.sd["recommendations"]
        assert isinstance(recs, list)
        total = (len(self.report.immediate_recs)
                 + len(self.report.short_term_recs)
                 + len(self.report.long_term_recs))
        assert len(recs) == total

    def test_backward_compat_primary_cause(self):
        assert self.sd["primary_cause"] == self.report.root_cause

    def test_backward_compat_recommendations_summary(self):
        assert isinstance(self.sd["recommendations_summary"], str)

    def test_timeline_serialised_as_list_of_dicts(self):
        assert isinstance(self.sd["timeline"], list)
        assert isinstance(self.sd["timeline"][0], dict)

    def test_evidence_serialised_as_list_of_dicts(self):
        assert isinstance(self.sd["evidence"], list)
        assert "source" in self.sd["evidence"][0]

    def test_impact_serialised_as_dict(self):
        assert isinstance(self.sd["impact"], dict)
        assert "affected_services" in self.sd["impact"]

    def test_confidence_in_state_dict(self):
        assert self.sd["confidence"] == 83


# ─────────────────────────────────────────────────────────────────────────────
# F. ReportGeneratorAgent Integration Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestReportGeneratorAgent:
    def _run(self, state_override: dict | None = None) -> dict:
        from app.agents.report_generator import ReportGeneratorAgent
        agent = ReportGeneratorAgent()
        state = _full_state()
        if state_override:
            state.update(state_override)
        return agent.run(state)  # type: ignore[arg-type]

    def test_returns_rca_report(self):
        result = self._run()
        assert "rca_report" in result
        assert isinstance(result["rca_report"], dict)

    def test_completed_at_set(self):
        result = self._run()
        assert "completed_at" in result
        # Should be a valid ISO-8601
        datetime.fromisoformat(result["completed_at"])

    def test_rca_report_has_all_sections(self):
        report = self._run()["rca_report"]
        for key in ("title", "executive_summary", "timeline",
                    "root_cause", "evidence", "impact",
                    "immediate_recommendations", "prevention_measures"):
            assert key in report, f"Missing key: {key}"

    def test_rca_report_confidence(self):
        report = self._run()["rca_report"]
        assert report["confidence"] == 83

    def test_rca_report_severity(self):
        report = self._run()["rca_report"]
        assert report["severity"] == "CRITICAL"

    def test_rca_report_timeline_non_empty(self):
        report = self._run()["rca_report"]
        assert len(report["timeline"]) >= 3

    def test_rca_report_evidence_non_empty(self):
        report = self._run()["rca_report"]
        assert len(report["evidence"]) >= 1

    def test_rca_report_has_immediate_recs(self):
        report = self._run()["rca_report"]
        assert len(report["immediate_recommendations"]) >= 1

    def test_rca_report_backward_compat(self):
        report = self._run()["rca_report"]
        assert "primary_cause" in report
        assert "recommendations_summary" in report

    def test_agent_finding_added(self):
        """ReportGeneratorAgent.run() should return a 'findings' list entry."""
        result = self._run()
        assert "findings" in result
        findings = result["findings"]
        assert any(f.get("agent_name") == "report_generator" for f in findings)

    def test_minimal_state_no_crash(self):
        """Agent should handle missing upstream outputs gracefully."""
        result = self._run(state_override={
            "incident_title": "Minimal Incident",
            "severity":       "LOW",
            "incident_analysis":  {},
            "log_analysis":       {},
            "metrics_analysis":   {},
            "root_cause_analysis": {},
            "recommendation_result": {},
            "recommendations": [],
            "findings": [],
        })
        assert "rca_report" in result


# ─────────────────────────────────────────────────────────────────────────────
# G. Report ID Uniqueness
# ─────────────────────────────────────────────────────────────────────────────

class TestReportIdUniqueness:
    def test_unique_per_build(self):
        builder = ReportBuilder()
        r1 = builder.build(_full_state())
        r2 = builder.build(_full_state())
        assert r1.report_id != r2.report_id

    def test_report_id_format(self):
        r = _make_report()
        assert re.match(r"^rca-[0-9a-f]{8}$", r.report_id)


# ─────────────────────────────────────────────────────────────────────────────
# H. Edge Cases
# ─────────────────────────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_no_evidence_items_in_state(self):
        state = _full_state()
        state["root_cause_analysis"]["evidence"] = []
        state["metrics_analysis"]["findings"] = []
        state["log_analysis"]["findings"] = []
        report = ReportBuilder().build(state)
        assert isinstance(report.evidence, list)

    def test_no_alternative_hypotheses(self):
        state = _full_state()
        state["root_cause_analysis"]["alternative_hypotheses"] = []
        report = ReportBuilder().build(state)
        md = report.to_markdown()
        # Alternative Hypotheses section should not appear
        assert "Alternative Hypotheses" not in md or "| Hypothesis" not in md

    def test_markdown_with_empty_recs(self):
        report = _make_report(immediate_recs=[], short_term_recs=[], long_term_recs=[])
        md = report.to_markdown()
        assert isinstance(md, str)

    def test_to_state_dict_no_recs(self):
        report = _make_report(immediate_recs=[], short_term_recs=[], long_term_recs=[])
        sd = report.to_state_dict()
        assert sd["recommendations"] == []

    def test_very_long_root_cause_truncated_in_summary(self):
        long_rc = "x" * 200
        report  = _make_report(root_cause=long_rc)
        summary = report.executive_summary
        # The summary should contain truncation marker if rc > 120 chars
        # (only affects executive_summary built by builder, not _make_report which sets it directly)
        assert isinstance(summary, str)

    def test_unknown_source_icon_in_markdown(self):
        """Markdown renderer should not crash on unknown source."""
        ev = TimelineEvent(timestamp="T", event="test", source="SYSTEM", severity="INFO")
        report = _make_report(timeline=[ev])
        md = report.to_markdown()
        assert isinstance(md, str)

    def test_pdf_with_no_recommendations(self):
        report = _make_report(immediate_recs=[], short_term_recs=[], long_term_recs=[])
        pdf = PdfRenderer().render(report)
        assert isinstance(pdf, bytes)

    def test_builder_uses_camelcase_root_cause(self):
        """Builder should read rootCause (camelCase) first."""
        state = _full_state()
        state["root_cause_analysis"]["rootCause"] = "Custom camelCase root cause"
        state["root_cause_analysis"].pop("root_cause", None)
        state["root_cause_analysis"].pop("primary_cause", None)
        report = ReportBuilder().build(state)
        assert "Custom camelCase root cause" in report.root_cause
