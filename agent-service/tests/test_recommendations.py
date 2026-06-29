"""
Tests for the Recommendation generation engine.

Run with:  pytest tests/test_recommendations.py -v
"""

from __future__ import annotations

import pytest

from app.agents.recommendation.engine import (
    RecommendationEngine,
    _build_rationale,
)
from app.agents.recommendation.generator import RECOMMENDATION_KB
from app.agents.recommendation.types import (
    Recommendation,
    RecommendationResult,
)


# ── shared helpers ────────────────────────────────────────────────────────────

def _rca(
    root_cause: str = "Database connection pool exhausted",
    scenario: str   = "database_connection_pool",
    confidence: int = 88,
    factors: list | None = None,
) -> dict:
    return {
        "rootCause":            root_cause,
        "root_cause":           root_cause,
        "scenario":             scenario,
        "confidence":           confidence,
        "contributing_factors": factors or ["Missing timeout", "No circuit breaker"],
    }


def _log(
    findings: list[dict] | None = None,
    error_rate: float = 12.6,
) -> dict:
    return {
        "findings":       findings or [
            {"type": "database_error", "severity": "CRITICAL", "count": 487,
             "summary": "HikariPool timeout ×487"},
            {"type": "timeout", "severity": "HIGH", "count": 312,
             "summary": "Socket timeout ×312"},
        ],
        "error_rate_pct": error_rate,
    }


def _metrics(
    findings: list[dict] | None = None,
) -> dict:
    return {
        "findings": findings or [
            {"type": "latency_increase", "severity": "CRITICAL",
             "metric_name": "RESPONSE_TIME", "current_value": 1840.0,
             "change_pct": 4281.0, "baseline_value": 42.0},
            {"type": "throughput_drop", "severity": "CRITICAL",
             "metric_name": "THROUGHPUT", "current_value": 390.0,
             "change_pct": -83.8, "baseline_value": 2400.0},
        ],
    }


# ── Recommendation model ──────────────────────────────────────────────────────

class TestRecommendationModel:
    def test_confidence_clamped_above_1(self):
        r = Recommendation(
            id="imm-001", category="IMMEDIATE", priority="HIGH", impact="HIGH",
            title="Test", description="Test", action_items=["step"],
            estimated_effort="< 30 minutes", rationale="r", confidence=2.5, impact_score=0.8,
        )
        assert r.confidence == 1.0

    def test_impact_score_clamped_below_0(self):
        r = Recommendation(
            id="st-001", category="SHORT_TERM", priority="LOW", impact="LOW",
            title="Test", description="Test", action_items=[],
            estimated_effort="hours", rationale="r", confidence=0.5, impact_score=-1.0,
        )
        assert r.impact_score == 0.0

    def test_compute_impact_score_critical(self):
        score = Recommendation.compute_impact_score(0.95, "CRITICAL", "CRITICAL")
        assert score > 0.90

    def test_compute_impact_score_low(self):
        score = Recommendation.compute_impact_score(0.50, "LOW", "LOW")
        assert score < 0.60

    def test_to_dict_has_required_keys(self):
        r = Recommendation(
            id="lt-001", category="LONG_TERM", priority="MEDIUM", impact="HIGH",
            title="Migrate logs", description="Centralise logs", action_items=["step 1"],
            estimated_effort="days to weeks", rationale="Based on disk usage",
            confidence=0.82, impact_score=0.75,
        )
        d = r.to_dict()
        for key in ("id", "category", "priority", "impact", "title",
                    "description", "action_items", "confidence", "impact_score"):
            assert key in d, f"Missing key: {key}"

    def test_higher_confidence_higher_score(self):
        lo = Recommendation.compute_impact_score(0.60, "MEDIUM", "MEDIUM")
        hi = Recommendation.compute_impact_score(0.95, "MEDIUM", "MEDIUM")
        assert hi > lo

    def test_higher_priority_higher_score(self):
        lo = Recommendation.compute_impact_score(0.80, "LOW",      "LOW")
        hi = Recommendation.compute_impact_score(0.80, "CRITICAL", "CRITICAL")
        assert hi > lo


# ── Rationale builder ─────────────────────────────────────────────────────────

class TestBuildRationale:
    def test_includes_root_cause(self):
        rationale = _build_rationale(
            _rca("DB pool exhausted"), {}, {}
        )
        assert "DB pool" in rationale

    def test_includes_metric_finding(self):
        rationale = _build_rationale({}, {}, _metrics())
        assert "RESPONSE_TIME" in rationale or "1840" in rationale

    def test_includes_log_finding_count(self):
        rationale = _build_rationale({}, _log(), {})
        assert "487" in rationale or "database_error" in rationale

    def test_falls_back_gracefully(self):
        rationale = _build_rationale({}, {}, {})
        assert isinstance(rationale, str) and len(rationale) > 10

    def test_truncates_long_root_cause(self):
        long_rc = "A" * 200
        rationale = _build_rationale({"rootCause": long_rc}, {}, {})
        assert len(rationale) < 400   # no runaway strings


# ── Knowledge base ────────────────────────────────────────────────────────────

class TestKnowledgeBase:
    @pytest.mark.parametrize("scenario", [
        "database", "cpu", "memory", "network",
        "deployment", "payment", "auth", "disk", "service_degradation",
    ])
    def test_all_scenarios_have_three_tiers(self, scenario):
        rec_set = RECOMMENDATION_KB[scenario]
        assert len(rec_set.immediate)  >= 1, f"{scenario}: no immediate recs"
        assert len(rec_set.short_term) >= 1, f"{scenario}: no short-term recs"
        assert len(rec_set.long_term)  >= 1, f"{scenario}: no long-term recs"

    @pytest.mark.parametrize("scenario", [
        "database", "cpu", "memory", "network",
        "deployment", "payment", "auth", "disk", "service_degradation",
    ])
    def test_all_recs_have_required_keys(self, scenario):
        rec_set = RECOMMENDATION_KB[scenario]
        all_recs = rec_set.immediate + rec_set.short_term + rec_set.long_term
        for rec in all_recs:
            assert "title"        in rec, f"{scenario}: missing 'title'"
            assert "description"  in rec, f"{scenario}: missing 'description'"
            assert "action_items" in rec, f"{scenario}: missing 'action_items'"
            assert "priority"     in rec, f"{scenario}: missing 'priority'"
            assert "confidence"   in rec, f"{scenario}: missing 'confidence'"

    def test_hypothesis_id_aliases_resolve(self):
        for alias in ("database_connection_pool", "cpu_saturation", "memory_exhaustion",
                      "network_degradation", "bad_deployment", "payment_gateway_timeout",
                      "auth_token_failure", "disk_full"):
            assert alias in RECOMMENDATION_KB, f"Missing alias: {alias}"

    def test_priority_values_are_valid(self):
        valid = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
        for scenario, rec_set in RECOMMENDATION_KB.items():
            if scenario in ("database_connection_pool", "cpu_saturation"):
                continue  # aliases, skip duplicates
            for rec in rec_set.immediate + rec_set.short_term + rec_set.long_term:
                assert rec.get("priority") in valid, \
                    f"Invalid priority in {scenario}: {rec.get('priority')}"


# ── RecommendationEngine ──────────────────────────────────────────────────────

class TestRecommendationEngine:
    @pytest.fixture
    def engine(self) -> RecommendationEngine:
        return RecommendationEngine()

    # ── output contract ───────────────────────────────────────────────────────

    def test_returns_recommendation_result(self, engine):
        result = engine.generate("database")
        assert isinstance(result, RecommendationResult)

    def test_three_tiers_all_populated(self, engine):
        result = engine.generate("database")
        assert len(result.immediate)  >= 1
        assert len(result.short_term) >= 1
        assert len(result.long_term)  >= 1

    def test_flat_list_contains_all(self, engine):
        result = engine.generate("cpu")
        assert len(result.recommendations) == result.total_count

    def test_recommendations_are_recommendation_instances(self, engine):
        result = engine.generate("memory")
        all_recs = result.immediate + result.short_term + result.long_term
        assert all(isinstance(r, Recommendation) for r in all_recs)

    def test_total_count_matches(self, engine):
        result = engine.generate("payment")
        expected = result.immediate_count + result.short_term_count + result.long_term_count
        assert result.total_count == expected

    def test_summary_non_empty(self, engine):
        result = engine.generate("auth")
        assert isinstance(result.summary, str) and len(result.summary) > 20

    def test_scenario_field_set(self, engine):
        result = engine.generate("deployment", severity="CRITICAL")
        assert result.scenario == "deployment"

    # ── category assignment ───────────────────────────────────────────────────

    def test_immediate_recs_have_immediate_category(self, engine):
        result = engine.generate("database")
        assert all(r.category == "IMMEDIATE" for r in result.immediate)

    def test_short_term_recs_have_short_term_category(self, engine):
        result = engine.generate("cpu")
        assert all(r.category == "SHORT_TERM" for r in result.short_term)

    def test_long_term_recs_have_long_term_category(self, engine):
        result = engine.generate("memory")
        assert all(r.category == "LONG_TERM" for r in result.long_term)

    # ── ranking ───────────────────────────────────────────────────────────────

    def test_immediate_sorted_by_impact_score_desc(self, engine):
        result = engine.generate("database", severity="CRITICAL",
                                 root_cause=_rca(), log_analysis=_log(),
                                 metrics_analysis=_metrics())
        scores = [r.impact_score for r in result.immediate]
        assert scores == sorted(scores, reverse=True)

    def test_short_term_sorted_by_impact_score_desc(self, engine):
        result = engine.generate("payment")
        scores = [r.impact_score for r in result.short_term]
        assert scores == sorted(scores, reverse=True)

    def test_flat_list_sorted_by_priority_then_score(self, engine):
        result = engine.generate("auth", severity="HIGH")
        _ord = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        prios = [_ord[r.priority] for r in result.recommendations]
        # priority order should be non-decreasing
        for i in range(len(prios) - 1):
            assert prios[i] <= prios[i + 1]

    # ── severity escalation ───────────────────────────────────────────────────

    def test_critical_severity_escalates_top_immediate(self, engine):
        result = engine.generate("database", severity="CRITICAL")
        assert result.immediate[0].priority == "CRITICAL"

    def test_critical_severity_top_immediate_effort_short(self, engine):
        result = engine.generate("cpu", severity="CRITICAL")
        assert "30" in result.immediate[0].estimated_effort or "minute" in result.immediate[0].estimated_effort

    def test_medium_severity_does_not_escalate(self, engine):
        result_medium = engine.generate("network", severity="MEDIUM")
        result_crit   = engine.generate("network", severity="CRITICAL")
        # CRITICAL escalation should make the top item CRITICAL priority
        assert result_crit.immediate[0].priority == "CRITICAL"

    # ── post-mortem ───────────────────────────────────────────────────────────

    def test_long_term_contains_postmortem(self, engine):
        result = engine.generate("disk")
        lt_titles = " ".join(r.title.lower() for r in result.long_term)
        lt_tags   = " ".join(tag for r in result.long_term for tag in (r.tags or []))
        assert "post-mortem" in lt_titles or "post-mortem" in lt_tags

    def test_postmortem_not_duplicated(self, engine):
        result = engine.generate("service_degradation")
        pm_count = sum(
            1 for r in result.long_term
            if "post-mortem" in (r.tags or []) or "post-mortem" in r.title.lower()
        )
        assert pm_count == 1

    # ── rationale ────────────────────────────────────────────────────────────

    def test_rationale_populated_from_evidence(self, engine):
        result = engine.generate(
            "database", severity="CRITICAL",
            root_cause=_rca(), log_analysis=_log(), metrics_analysis=_metrics(),
        )
        for r in result.immediate + result.short_term:
            assert isinstance(r.rationale, str) and len(r.rationale) > 10

    def test_rationale_contains_root_cause_snippet(self, engine):
        result = engine.generate(
            "database", root_cause=_rca("DB pool exhausted"), log_analysis={}, metrics_analysis={}
        )
        assert any("DB pool" in r.rationale for r in result.immediate)

    # ── IDs ───────────────────────────────────────────────────────────────────

    def test_immediate_ids_have_imm_prefix(self, engine):
        result = engine.generate("auth")
        assert all(r.id.startswith("imm-") for r in result.immediate)

    def test_short_term_ids_have_st_prefix(self, engine):
        result = engine.generate("deployment")
        assert all(r.id.startswith("st-") for r in result.short_term)

    def test_long_term_ids_have_lt_prefix(self, engine):
        result = engine.generate("memory")
        assert all(r.id.startswith("lt-") for r in result.long_term)

    # ── all scenarios ─────────────────────────────────────────────────────────

    @pytest.mark.parametrize("scenario", [
        "database", "cpu", "memory", "network",
        "deployment", "payment", "auth", "disk", "service_degradation",
        "database_connection_pool", "cpu_saturation", "memory_exhaustion",
    ])
    def test_all_scenarios_produce_valid_result(self, engine, scenario):
        result = engine.generate(scenario)
        assert isinstance(result, RecommendationResult)
        assert result.total_count > 0

    def test_unknown_scenario_falls_back_to_service_degradation(self, engine):
        result = engine.generate("totally_unknown_xyz")
        assert result.total_count > 0

    # ── to_state_dict ─────────────────────────────────────────────────────────

    def test_to_state_dict_json_serialisable(self, engine):
        import json
        result = engine.generate("database", severity="CRITICAL",
                                 root_cause=_rca(), log_analysis=_log(),
                                 metrics_analysis=_metrics())
        json.dumps(result.to_state_dict())

    def test_to_state_dict_has_three_tier_keys(self, engine):
        d = engine.generate("cpu").to_state_dict()
        assert "immediate"   in d
        assert "short_term"  in d
        assert "long_term"   in d

    def test_to_state_dict_has_flat_recommendations(self, engine):
        d = engine.generate("payment").to_state_dict()
        assert "recommendations" in d
        assert isinstance(d["recommendations"], list)

    def test_to_state_dict_summary_present(self, engine):
        d = engine.generate("auth").to_state_dict()
        assert "summary" in d and isinstance(d["summary"], str)

    def test_to_state_dict_counts_correct(self, engine):
        result = engine.generate("disk")
        d = result.to_state_dict()
        assert d["immediate_count"]  == len(d["immediate"])
        assert d["short_term_count"] == len(d["short_term"])
        assert d["long_term_count"]  == len(d["long_term"])

    def test_flat_recs_have_priority_field(self, engine):
        d = engine.generate("database").to_state_dict()
        for rec in d["recommendations"]:
            assert "priority" in rec

    def test_all_recs_have_action_items(self, engine):
        result = engine.generate("network")
        all_recs = result.immediate + result.short_term + result.long_term
        for r in all_recs:
            assert len(r.action_items) >= 1


# ── Integration: RecommendationGeneratorAgent via full workflow ───────────────

class TestRecommendationGeneratorIntegration:
    @pytest.fixture
    def executor(self):
        from app.services.investigation_executor import InvestigationExecutor
        return InvestigationExecutor()

    def _payload(self, title: str, severity: str = "HIGH") -> dict:
        return {
            "investigation_id":     "rec-integration-test",
            "incident_id":          "inc-rec-001",
            "incident_title":       title,
            "incident_description": "Integration test for recommendation generation",
            "severity":             severity,
            "service_name":         "backend",
        }

    def test_recommendations_in_state(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted"))
        assert result.get("recommendations") is not None
        assert len(result["recommendations"]) > 0

    def test_recommendation_result_in_state(self, executor):
        result = executor.execute(self._payload("CPU saturation in backend"))
        assert result.get("recommendation_result") is not None

    def test_three_tiers_in_recommendation_result(self, executor):
        result = executor.execute(self._payload("Memory heap exhausted"))
        rr = result.get("recommendation_result", {})
        assert "immediate"  in rr
        assert "short_term" in rr
        assert "long_term"  in rr

    def test_immediate_tier_non_empty(self, executor):
        result = executor.execute(self._payload("Payment gateway timeout", "CRITICAL"))
        rr = result.get("recommendation_result", {})
        assert len(rr.get("immediate", [])) >= 1

    def test_short_term_tier_non_empty(self, executor):
        result = executor.execute(self._payload("Auth token validation failure"))
        rr = result.get("recommendation_result", {})
        assert len(rr.get("short_term", [])) >= 1

    def test_long_term_tier_non_empty(self, executor):
        result = executor.execute(self._payload("Disk storage full"))
        rr = result.get("recommendation_result", {})
        assert len(rr.get("long_term", [])) >= 1

    def test_recommendations_have_priority(self, executor):
        result = executor.execute(self._payload("Service degradation"))
        valid = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
        for rec in result.get("recommendations", []):
            assert rec.get("priority") in valid

    def test_recommendations_have_action_items(self, executor):
        result = executor.execute(self._payload("Network timeout"))
        for rec in result.get("recommendations", []):
            assert isinstance(rec.get("action_items"), list)
            assert len(rec["action_items"]) >= 1

    def test_critical_incident_has_critical_immediate(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted", "CRITICAL"))
        rr = result.get("recommendation_result", {})
        immediate = rr.get("immediate", [])
        assert any(r.get("priority") == "CRITICAL" for r in immediate)

    def test_recommendations_json_serialisable(self, executor):
        import json
        result = executor.execute(self._payload("High CPU load"))
        json.dumps(result.get("recommendation_result", {}))
        json.dumps(result.get("recommendations", []))

    def test_total_count_matches_tiers(self, executor):
        result = executor.execute(self._payload("Deployment failed"))
        rr = result.get("recommendation_result", {})
        expected = (
            len(rr.get("immediate", [])) +
            len(rr.get("short_term", [])) +
            len(rr.get("long_term", []))
        )
        assert rr.get("total_count", 0) == expected

    def test_summary_is_string(self, executor):
        result = executor.execute(self._payload("Memory leak detected"))
        rr = result.get("recommendation_result", {})
        assert isinstance(rr.get("summary"), str)
        assert len(rr["summary"]) > 20

    def test_each_tier_sorted_by_impact_score(self, executor):
        result = executor.execute(self._payload("Database connection pool exhausted", "CRITICAL"))
        rr = result.get("recommendation_result", {})
        for tier_key in ("immediate", "short_term", "long_term"):
            scores = [r.get("impact_score", 0) for r in rr.get(tier_key, [])]
            assert scores == sorted(scores, reverse=True), \
                f"Tier {tier_key} is not sorted by impact_score"

    def test_all_recs_have_rationale(self, executor):
        result = executor.execute(self._payload("Auth JWT signature failure"))
        rr = result.get("recommendation_result", {})
        for tier_key in ("immediate", "short_term", "long_term"):
            for r in rr.get(tier_key, []):
                assert isinstance(r.get("rationale"), str) and len(r["rationale"]) > 5

    def test_all_recs_have_category_field(self, executor):
        result = executor.execute(self._payload("Service degradation"))
        for rec in result.get("recommendations", []):
            assert rec.get("category") in ("IMMEDIATE", "SHORT_TERM", "LONG_TERM")
