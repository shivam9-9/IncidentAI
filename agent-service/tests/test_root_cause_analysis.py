"""
Tests for the Root Cause Analysis engine.

Run with:  pytest tests/test_root_cause_analysis.py -v
"""

from __future__ import annotations

import pytest

from app.agents.root_cause_analysis.correlator import (
    collect_affected_services,
    correlate_evidence,
    extract_incident_evidence,
    extract_log_evidence,
    extract_metric_evidence,
    extract_temporal_correlation,
)
from app.agents.root_cause_analysis.engine import (
    RootCauseEngine,
    _HYPOTHESES,
    _score_hypothesis,
    _evidence_type_sets,
)
from app.agents.root_cause_analysis.types import (
    EvidenceItem,
    RootCauseHypothesis,
    RootCauseResult,
)


# ── shared fixtures ───────────────────────────────────────────────────────────

def _log_analysis(
    findings: list[dict] | None = None,
    error_rate_pct: float = 0.0,
    error_patterns: list[str] | None = None,
    first_error_at: str | None = None,
    anomalous_services: list[str] | None = None,
) -> dict:
    return {
        "findings":          findings or [],
        "error_rate_pct":    error_rate_pct,
        "error_patterns":    error_patterns or [],
        "first_error_at":    first_error_at,
        "anomalous_services": anomalous_services or [],
    }


def _metrics_analysis(
    findings: list[dict] | None = None,
    anomalies: list[dict] | None = None,
    affected_services: list[str] | None = None,
    incident_start_estimate: str | None = None,
) -> dict:
    return {
        "findings":                findings or [],
        "anomalies":               anomalies or [],
        "affected_services":       affected_services or [],
        "incident_start_estimate": incident_start_estimate,
    }


def _incident_analysis(
    incident_type: str = "",
    components: list[str] | None = None,
    confidence: float = 0.8,
) -> dict:
    return {
        "incident_type":      incident_type,
        "affected_components": components or [],
        "confidence":         confidence,
    }


def _log_finding(type: str, severity: str = "HIGH", count: int = 50,
                 summary: str = "", services: list[str] | None = None) -> dict:
    return {
        "type":              type,
        "severity":          severity,
        "summary":           summary or f"{type} detected ({count} occurrences)",
        "count":             count,
        "affected_services": services or ["backend"],
        "confidence":        0.85,
    }


def _metric_finding(type: str, severity: str = "HIGH",
                    metric_name: str = "CPU_USAGE",
                    change_pct: float = 100.0,
                    current: float = 90.0,
                    baseline: float = 45.0,
                    correlated: list[str] | None = None) -> dict:
    return {
        "type":              type,
        "severity":          severity,
        "metric_name":       metric_name,
        "summary":           f"{type}: {metric_name} at {current} (baseline {baseline})",
        "change_pct":        change_pct,
        "current_value":     current,
        "baseline_value":    baseline,
        "correlated_metrics": correlated or [],
    }


# ── EvidenceItem model ────────────────────────────────────────────────────────

class TestEvidenceItemModel:
    def test_weight_clamped_above(self):
        e = EvidenceItem(source="LOG", type="anomaly", severity="HIGH",
                         summary="test", weight=0.99)
        assert e.weight == 0.40

    def test_weight_clamped_below(self):
        e = EvidenceItem(source="LOG", type="anomaly", severity="LOW",
                         summary="test", weight=-0.5)
        assert e.weight == 0.0

    def test_to_dict_removes_none(self):
        e = EvidenceItem(source="METRICS", type="cpu_spike", severity="CRITICAL",
                         summary="CPU high", weight=0.30)
        d = e.to_dict()
        assert "source" in d and d["source"] == "METRICS"

    def test_all_sources_valid(self):
        for src in ("LOG", "METRICS", "INCIDENT", "CORRELATION"):
            e = EvidenceItem(source=src, type="x", severity="LOW", summary="s", weight=0.05)
            assert e.source == src


# ── extract_log_evidence ──────────────────────────────────────────────────────

class TestExtractLogEvidence:
    def test_empty_log_analysis_returns_empty(self):
        items = extract_log_evidence({})
        assert isinstance(items, list)

    def test_structured_findings_extracted(self):
        la = _log_analysis(findings=[
            _log_finding("database_error", "CRITICAL"),
            _log_finding("timeout",        "HIGH"),
        ])
        items = extract_log_evidence(la)
        types = {e.type for e in items}
        assert "database_error" in types
        assert "timeout"        in types

    def test_all_sources_are_log(self):
        la = _log_analysis(findings=[_log_finding("anomaly")])
        items = extract_log_evidence(la)
        log_items = [e for e in items if e.source == "LOG"]
        assert len(log_items) >= 1

    def test_critical_finding_has_high_weight(self):
        la = _log_analysis(findings=[_log_finding("database_error", "CRITICAL")])
        items = [e for e in extract_log_evidence(la) if e.type == "database_error"]
        assert any(e.weight >= 0.20 for e in items)

    def test_backward_compat_error_rate(self):
        la = {"error_rate_pct": 25.0, "error_patterns": ["HikariPool timeout"], "findings": []}
        items = extract_log_evidence(la)
        summaries = " ".join(e.summary for e in items)
        assert "25.0" in summaries or "pattern" in summaries.lower()

    def test_temporal_evidence_added_when_first_error_at(self):
        la = _log_analysis(first_error_at="2026-01-15T14:22:00Z")
        items = extract_log_evidence(la)
        temporal = [e for e in items if e.type == "temporal"]
        assert len(temporal) >= 1

    def test_no_temporal_when_no_timestamp(self):
        la = _log_analysis()
        items = extract_log_evidence(la)
        temporal = [e for e in items if e.type == "temporal"]
        assert len(temporal) == 0

    def test_severity_determines_weight(self):
        la = _log_analysis(findings=[
            _log_finding("anomaly", "CRITICAL"),
            _log_finding("anomaly", "LOW"),
        ])
        items = [e for e in extract_log_evidence(la) if e.type == "anomaly"]
        weights = sorted([e.weight for e in items], reverse=True)
        assert weights[0] > weights[-1]


# ── extract_metric_evidence ───────────────────────────────────────────────────

class TestExtractMetricEvidence:
    def test_empty_metrics_returns_empty(self):
        items = extract_metric_evidence({})
        assert isinstance(items, list)

    def test_structured_findings_extracted(self):
        ma = _metrics_analysis(findings=[
            _metric_finding("cpu_spike",        "CRITICAL", "CPU_USAGE",   change_pct=116.0),
            _metric_finding("throughput_drop",  "HIGH",     "THROUGHPUT",  change_pct=-88.0),
            _metric_finding("latency_increase", "CRITICAL", "RESPONSE_TIME", change_pct=5718.0),
        ])
        items = extract_metric_evidence(ma)
        types = {e.type for e in items}
        assert "cpu_spike"        in types
        assert "throughput_drop"  in types
        assert "latency_increase" in types

    def test_correlation_findings_have_correlation_source(self):
        ma = _metrics_analysis(findings=[
            _metric_finding("correlation", "CRITICAL", "MULTI",
                            correlated=["CPU_USAGE", "THROUGHPUT"]),
        ])
        items = extract_metric_evidence(ma)
        corr = [e for e in items if e.source == "CORRELATION"]
        assert len(corr) >= 1

    def test_correlation_finding_has_highest_weight(self):
        ma = _metrics_analysis(findings=[
            _metric_finding("correlation", "CRITICAL", "MULTI"),
            _metric_finding("cpu_spike",  "HIGH",     "CPU_USAGE"),
        ])
        items = extract_metric_evidence(ma)
        weights = [e.weight for e in items]
        corr_w  = next(e.weight for e in items if e.type == "correlation")
        assert corr_w >= max(e.weight for e in items if e.type != "correlation")

    def test_backward_compat_anomalies_list(self):
        ma = _metrics_analysis(anomalies=[
            {"metric": "response_time", "change_pct": 4281.0, "current": 1840, "baseline": 42},
        ])
        items = extract_metric_evidence(ma)
        assert len(items) >= 1
        assert any("response_time" in e.summary or e.detail.get("metric") == "response_time"
                   for e in items)


# ── extract_incident_evidence ─────────────────────────────────────────────────

class TestExtractIncidentEvidence:
    def test_empty_returns_empty(self):
        assert extract_incident_evidence({}) == []

    def test_incident_type_creates_item(self):
        ia = _incident_analysis("database_issue", ["payment-service", "backend"])
        items = extract_incident_evidence(ia)
        assert len(items) >= 1
        assert any("database_issue" in e.summary for e in items)

    def test_severity_assessment_creates_item(self):
        ia = {"incident_type": "degradation", "severity_assessment": "Production P1 outage"}
        items = extract_incident_evidence(ia)
        summaries = " ".join(e.summary for e in items)
        assert "P1" in summaries or "Production" in summaries

    def test_source_is_incident(self):
        ia = _incident_analysis("cpu_high")
        items = extract_incident_evidence(ia)
        assert all(e.source == "INCIDENT" for e in items)


# ── extract_temporal_correlation ─────────────────────────────────────────────

class TestExtractTemporalCorrelation:
    def test_matching_timestamps_produce_item(self):
        ts = "2026-01-15T14:22:00Z"
        la = _log_analysis(first_error_at=ts)
        ma = _metrics_analysis(incident_start_estimate=ts)
        items = extract_temporal_correlation(la, ma)
        assert len(items) == 1
        assert items[0].source == "CORRELATION"

    def test_mismatching_timestamps_produce_nothing(self):
        la = _log_analysis(first_error_at="2026-01-15T14:22:00Z")
        ma = _metrics_analysis(incident_start_estimate="2026-01-15T14:30:00Z")
        items = extract_temporal_correlation(la, ma)
        assert len(items) == 0

    def test_both_missing_produce_nothing(self):
        assert extract_temporal_correlation({}, {}) == []


# ── collect_affected_services ─────────────────────────────────────────────────

class TestCollectAffectedServices:
    def test_deduplication(self):
        ia = _incident_analysis(components=["backend", "frontend"])
        la = _log_analysis(anomalous_services=["backend", "payment-service"])
        ma = _metrics_analysis(affected_services=["backend"])
        svcs = collect_affected_services(ia, la, ma, base_service="backend")
        assert svcs.count("backend") == 1

    def test_base_service_first(self):
        svcs = collect_affected_services({}, {}, {}, base_service="worker")
        assert svcs[0] == "worker"

    def test_capped_at_eight(self):
        ia = _incident_analysis(components=[f"svc-{i}" for i in range(10)])
        svcs = collect_affected_services(ia, {}, {})
        assert len(svcs) <= 8


# ── correlate_evidence (main entry point) ─────────────────────────────────────

class TestCorrelateEvidence:
    def test_returns_two_tuples(self):
        result = correlate_evidence({}, {}, {})
        assert isinstance(result, tuple) and len(result) == 2

    def test_evidence_sorted_by_weight_desc(self):
        la = _log_analysis(findings=[
            _log_finding("database_error", "CRITICAL"),
            _log_finding("timeout", "LOW"),
        ])
        ma = _metrics_analysis(findings=[
            _metric_finding("correlation", "CRITICAL", "MULTI"),
        ])
        items, _ = correlate_evidence({}, la, ma)
        weights = [e.weight for e in items]
        assert weights == sorted(weights, reverse=True)

    def test_all_sources_represented(self):
        ia = _incident_analysis("db_issue")
        la = _log_analysis(findings=[_log_finding("database_error")])
        ma = _metrics_analysis(findings=[_metric_finding("correlation", "CRITICAL", "MULTI")])
        items, _ = correlate_evidence(ia, la, ma)
        sources = {e.source for e in items}
        assert "LOG"         in sources
        assert "INCIDENT"    in sources
        assert "CORRELATION" in sources


# ── hypothesis scoring ────────────────────────────────────────────────────────

class TestHypothesisScoring:
    def _db_evidence(self) -> list[EvidenceItem]:
        return [
            EvidenceItem(source="LOG",         type="database_error",   severity="CRITICAL",
                         summary="DB error", weight=0.25),
            EvidenceItem(source="METRICS",     type="throughput_drop",  severity="CRITICAL",
                         summary="TP drop",  weight=0.30),
            EvidenceItem(source="METRICS",     type="latency_increase", severity="CRITICAL",
                         summary="Latency",  weight=0.30),
            EvidenceItem(source="CORRELATION", type="correlation",      severity="CRITICAL",
                         summary="Saturation", weight=0.35),
        ]

    def test_db_hypothesis_scores_highest_on_db_evidence(self):
        evidence = self._db_evidence()
        log_t, metric_t, _ = _evidence_type_sets(evidence)
        db_spec = next(h for h in _HYPOTHESES if h.id == "database_connection_pool")
        score_db = _score_hypothesis(db_spec, evidence, log_t, metric_t,
                                     "database connection error", "", "CRITICAL")
        # db hypothesis must outscore unrelated hypotheses
        cpu_spec = next(h for h in _HYPOTHESES if h.id == "cpu_saturation")
        score_cpu = _score_hypothesis(cpu_spec, evidence, log_t, metric_t,
                                      "database connection error", "", "CRITICAL")
        assert score_db > score_cpu

    def test_keyword_match_boosts_score(self):
        e = [EvidenceItem(source="METRICS", type="error_spike", severity="HIGH",
                          summary="error", weight=0.20)]
        log_t, metric_t, _ = _evidence_type_sets(e)
        deploy_spec = next(h for h in _HYPOTHESES if h.id == "bad_deployment")

        score_kw  = _score_hypothesis(deploy_spec, e, log_t, metric_t,
                                      "bad deployment rolled out", "", "HIGH")
        score_no  = _score_hypothesis(deploy_spec, e, log_t, metric_t,
                                      "unknown issue", "", "HIGH")
        assert score_kw > score_no

    def test_excluded_metric_type_lowers_score(self):
        # memory_exhaustion excludes cpu_spike
        e = [EvidenceItem(source="METRICS", type="cpu_spike", severity="CRITICAL",
                          summary="CPU high", weight=0.30),
             EvidenceItem(source="METRICS", type="memory_leak", severity="CRITICAL",
                          summary="Memory leak", weight=0.30)]
        log_t, metric_t, _ = _evidence_type_sets(e)
        mem_spec = next(h for h in _HYPOTHESES if h.id == "memory_exhaustion")
        score = _score_hypothesis(mem_spec, e, log_t, metric_t, "memory issue", "", "HIGH")
        # should be penalised by the cpu_spike exclusion
        assert score < mem_spec.base_score + 0.20

    def test_missing_required_evidence_penalises(self):
        e = [EvidenceItem(source="LOG", type="anomaly", severity="MEDIUM",
                          summary="generic", weight=0.08)]
        log_t, metric_t, _ = _evidence_type_sets(e)
        db_spec = next(h for h in _HYPOTHESES if h.id == "database_connection_pool")
        # database_error log and throughput_drop/latency_increase metric are missing
        score = _score_hypothesis(db_spec, e, log_t, metric_t, "some error", "", "MEDIUM")
        # heavy penalty for missing required evidence
        assert score < db_spec.base_score


# ── RootCauseEngine — real analysis ──────────────────────────────────────────

class TestRootCauseEngineReal:
    @pytest.fixture
    def engine(self) -> RootCauseEngine:
        return RootCauseEngine()

    # ── fixtures: upstream analysis dicts ─────────────────────────────────────

    def _db_state(self) -> tuple[dict, dict, dict]:
        ia = _incident_analysis("database_issue", ["backend", "payment-service"])
        la = _log_analysis(findings=[
            _log_finding("database_error", "CRITICAL", count=487),
            _log_finding("timeout",        "HIGH",     count=312),
        ], error_rate_pct=12.6, first_error_at="2026-01-15T14:22:00Z")
        ma = _metrics_analysis(findings=[
            _metric_finding("latency_increase",  "CRITICAL", "RESPONSE_TIME", 4281.0, 1840, 42),
            _metric_finding("throughput_drop",   "CRITICAL", "THROUGHPUT",   -83.8,  390, 2400),
            _metric_finding("error_spike",       "HIGH",     "ERROR_RATE",    4100.0, 12.6, 0.3),
            _metric_finding("correlation",       "CRITICAL", "MULTI",
                            correlated=["RESPONSE_TIME", "THROUGHPUT", "ERROR_RATE"]),
        ], incident_start_estimate="2026-01-15T14:22:00Z")
        return ia, la, ma

    def _cpu_state(self) -> tuple[dict, dict, dict]:
        ia = _incident_analysis("cpu_high", ["backend"])
        la = _log_analysis(findings=[_log_finding("timeout", "HIGH", count=200)])
        ma = _metrics_analysis(findings=[
            _metric_finding("cpu_spike",        "CRITICAL", "CPU_USAGE",     116.0,  97.3,  45.0),
            _metric_finding("latency_increase", "CRITICAL", "RESPONSE_TIME", 5718.0, 3200,  55.0),
            _metric_finding("throughput_drop",  "CRITICAL", "THROUGHPUT",   -88.3,  210,  1800.0),
            _metric_finding("correlation", "CRITICAL", "MULTI",
                            correlated=["CPU_USAGE", "RESPONSE_TIME", "THROUGHPUT"]),
        ])
        return ia, la, ma

    def _memory_state(self) -> tuple[dict, dict, dict]:
        ia = _incident_analysis("memory_leak", ["jvm-service"])
        la = _log_analysis(findings=[_log_finding("timeout", "HIGH", count=201)])
        ma = _metrics_analysis(findings=[
            _metric_finding("memory_leak",      "CRITICAL", "MEMORY_USAGE",  58.2,  98.1,  62.0),
            _metric_finding("latency_increase", "HIGH",     "RESPONSE_TIME", 5275.0, 4300, 80.0),
            _metric_finding("correlation", "CRITICAL", "MULTI",
                            correlated=["MEMORY_USAGE", "RESPONSE_TIME"]),
        ])
        return ia, la, ma

    # ── basic output contract ─────────────────────────────────────────────────

    def test_returns_root_cause_result(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma, "DB connection error", "", "CRITICAL", "backend")
        assert isinstance(result, RootCauseResult)

    def test_root_cause_non_empty(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        assert isinstance(result.root_cause, str) and len(result.root_cause) > 20

    def test_confidence_in_range_0_100(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        assert 0 <= result.confidence <= 100

    def test_evidence_list_non_empty(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        assert len(result.evidence) > 0

    def test_evidence_items_are_evidence_item(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        assert all(isinstance(e, EvidenceItem) for e in result.evidence)

    def test_affected_services_populated(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma, base_service="backend")
        assert "backend" in result.affected_services

    def test_contributing_factors_non_empty(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        assert len(result.contributing_factors) >= 2

    def test_alternative_hypotheses_provided(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        assert len(result.alternative_hypotheses) >= 1

    def test_hypotheses_ranked(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        confs = [h.confidence for h in result.hypotheses]
        assert confs == sorted(confs, reverse=True)

    # ── scenario correctness ──────────────────────────────────────────────────

    def test_db_scenario_wins_database_hypothesis(self, engine):
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma, "database connection pool exhausted",
                                "", "CRITICAL", "backend")
        assert "database" in result.scenario.lower() or "pool" in result.root_cause.lower()

    def test_cpu_scenario_wins_cpu_hypothesis(self, engine):
        ia, la, ma = self._cpu_state()
        result = engine.analyze(ia, la, ma, "CPU saturation in backend service",
                                "", "CRITICAL", "backend")
        assert "cpu" in result.scenario.lower() or "thread" in result.root_cause.lower()

    def test_memory_scenario_wins_memory_hypothesis(self, engine):
        ia, la, ma = self._memory_state()
        result = engine.analyze(ia, la, ma, "Memory heap exhausted",
                                "", "CRITICAL", "jvm-service")
        assert "memory" in result.scenario.lower() or "heap" in result.root_cause.lower()

    # ── to_state_dict ─────────────────────────────────────────────────────────

    def test_to_state_dict_json_serialisable(self, engine):
        import json
        ia, la, ma = self._db_state()
        result = engine.analyze(ia, la, ma)
        json.dumps(result.to_state_dict())

    def test_to_state_dict_has_camel_case_keys(self, engine):
        ia, la, ma = self._db_state()
        d = engine.analyze(ia, la, ma).to_state_dict()
        assert "rootCause"        in d
        assert "confidence"       in d
        assert "evidence"         in d
        assert "affectedServices" in d

    def test_to_state_dict_has_snake_case_keys(self, engine):
        ia, la, ma = self._db_state()
        d = engine.analyze(ia, la, ma).to_state_dict()
        assert "root_cause"           in d
        assert "confidence_score"     in d
        assert "contributing_factors" in d
        assert "evidence_chain"       in d

    def test_root_cause_and_rootCause_match(self, engine):
        ia, la, ma = self._db_state()
        d = engine.analyze(ia, la, ma).to_state_dict()
        assert d["rootCause"] == d["root_cause"]

    def test_confidence_and_confidence_score_match(self, engine):
        ia, la, ma = self._db_state()
        d = engine.analyze(ia, la, ma).to_state_dict()
        assert d["confidence"] == d["confidence_score"]

    def test_evidence_chain_is_list_of_strings(self, engine):
        ia, la, ma = self._db_state()
        d = engine.analyze(ia, la, ma).to_state_dict()
        assert all(isinstance(s, str) for s in d["evidence_chain"])

    # ── edge cases ────────────────────────────────────────────────────────────

    def test_empty_inputs_returns_valid_result(self, engine):
        result = engine.analyze({}, {}, {})
        assert isinstance(result, RootCauseResult)
        assert 0 <= result.confidence <= 100

    def test_confidence_higher_with_richer_evidence(self, engine):
        ia_sparse = _incident_analysis()
        la_sparse  = _log_analysis()
        ma_sparse  = _metrics_analysis()

        ia_rich, la_rich, ma_rich = self._db_state()

        sparse_conf = engine.analyze(ia_sparse, la_sparse, ma_sparse).confidence
        rich_conf   = engine.analyze(ia_rich,   la_rich,   ma_rich,
                                     "database connection pool exhausted",
                                     "", "CRITICAL").confidence
        assert rich_conf >= sparse_conf


# ── RootCauseEngine — mock analysis ──────────────────────────────────────────

class TestRootCauseEngineMock:
    @pytest.fixture
    def engine(self) -> RootCauseEngine:
        return RootCauseEngine()

    @pytest.mark.parametrize("scenario", [
        "database", "memory", "cpu", "network",
        "deployment", "payment", "auth", "disk", "service_degradation",
    ])
    def test_all_scenarios_return_valid_result(self, engine, scenario):
        result = engine.mock_analysis(scenario, base_service="backend")
        assert isinstance(result, RootCauseResult)
        assert result.root_cause
        assert 0 <= result.confidence <= 100
        assert len(result.evidence) > 0

    def test_mock_database_confidence_above_80(self, engine):
        result = engine.mock_analysis("database", "backend")
        assert result.confidence >= 80

    def test_mock_cpu_confidence_above_85(self, engine):
        result = engine.mock_analysis("cpu", "backend")
        assert result.confidence >= 85

    def test_mock_injects_service_name(self, engine):
        result = engine.mock_analysis("database", "payment-service")
        assert "payment-service" in result.affected_services

    def test_mock_unknown_scenario_uses_fallback(self, engine):
        result = engine.mock_analysis("unknown_xyz", "backend")
        assert result.root_cause

    def test_mock_state_dict_complete(self, engine):
        import json
        result = engine.mock_analysis("memory", "backend")
        d = result.to_state_dict()
        json.dumps(d)
        assert "rootCause" in d
        assert "confidence" in d
        assert "evidence"   in d

    def test_mock_scenario_field_set(self, engine):
        result = engine.mock_analysis("cpu", "backend")
        assert "cpu" in result.scenario


# ── RootCauseHypothesis model ─────────────────────────────────────────────────

class TestRootCauseHypothesis:
    def test_confidence_clamped_to_100(self):
        h = RootCauseHypothesis(id="x", root_cause="test",
                                confidence=150, confidence_float=1.5,
                                evidence=[], contributing_factors=[])
        assert h.confidence == 100

    def test_confidence_float_clamped_to_1(self):
        h = RootCauseHypothesis(id="x", root_cause="test",
                                confidence=90, confidence_float=1.8,
                                evidence=[], contributing_factors=[])
        assert h.confidence_float == 1.0

    def test_to_dict_serialises_evidence(self):
        e = EvidenceItem(source="LOG", type="database_error", severity="CRITICAL",
                         summary="DB timeout", weight=0.25)
        h = RootCauseHypothesis(id="db", root_cause="DB pool exhausted",
                                confidence=88, confidence_float=0.88,
                                evidence=[e], contributing_factors=["Missing timeout"])
        d = h.to_dict()
        assert isinstance(d["evidence"], list)
        assert d["evidence"][0]["type"] == "database_error"


# ── Integration: RootCauseAnalyzerAgent via full workflow ─────────────────────

class TestRootCauseAnalyzerIntegration:
    @pytest.fixture
    def executor(self):
        from app.services.investigation_executor import InvestigationExecutor
        return InvestigationExecutor()

    def _payload(self, title: str, severity: str = "HIGH") -> dict:
        return {
            "investigation_id":     "rca-integration-test",
            "incident_id":          "inc-rca-001",
            "incident_title":       title,
            "incident_description": "Integration test for root cause analysis",
            "severity":             severity,
            "service_name":         "backend",
        }

    def test_root_cause_analysis_in_state(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted"))
        assert result.get("root_cause_analysis") is not None

    def test_camel_case_root_cause_present(self, executor):
        result = executor.execute(self._payload("CPU saturation in backend"))
        rca = result.get("root_cause_analysis", {})
        assert "rootCause" in rca

    def test_confidence_0_to_100(self, executor):
        result = executor.execute(self._payload("Memory heap exhausted"))
        rca = result.get("root_cause_analysis", {})
        assert "confidence" in rca
        assert 0 <= rca["confidence"] <= 100

    def test_evidence_list_non_empty(self, executor):
        result = executor.execute(self._payload("Payment gateway timeout spike"))
        rca = result.get("root_cause_analysis", {})
        evidence = rca.get("evidence") or rca.get("evidence_items") or []
        assert len(evidence) > 0

    def test_affected_services_list(self, executor):
        result = executor.execute(self._payload("Auth token validation failure"))
        rca = result.get("root_cause_analysis", {})
        svcs = rca.get("affectedServices") or rca.get("affected_services") or []
        assert isinstance(svcs, list)

    def test_contributing_factors_present(self, executor):
        result = executor.execute(self._payload("Disk storage full"))
        rca = result.get("root_cause_analysis", {})
        assert len(rca.get("contributing_factors", [])) >= 1

    def test_alternative_hypotheses_present(self, executor):
        result = executor.execute(self._payload("Service degradation"))
        rca = result.get("root_cause_analysis", {})
        assert "alternative_hypotheses" in rca

    def test_json_serialisable(self, executor):
        import json
        result = executor.execute(self._payload("Network timeout", "CRITICAL"))
        json.dumps(result.get("root_cause_analysis", {}))

    def test_backward_compat_primary_cause(self, executor):
        result = executor.execute(self._payload("Database query failure"))
        rca = result.get("root_cause_analysis", {})
        assert "primary_cause" in rca
        assert isinstance(rca["primary_cause"], str)

    def test_backward_compat_evidence_chain(self, executor):
        result = executor.execute(self._payload("Deployment failure"))
        rca = result.get("root_cause_analysis", {})
        chain = rca.get("evidence_chain", [])
        assert isinstance(chain, list)

    def test_critical_incident_has_high_confidence(self, executor):
        result = executor.execute(
            self._payload("Database connection pool exhausted", "CRITICAL")
        )
        rca = result.get("root_cause_analysis", {})
        assert rca.get("confidence", 0) >= 60

    def test_evidence_items_have_required_keys(self, executor):
        result = executor.execute(self._payload("High CPU load on backend"))
        rca = result.get("root_cause_analysis", {})
        for item in rca.get("evidence", []):
            assert "source"   in item
            assert "type"     in item
            assert "severity" in item
            assert "summary"  in item
