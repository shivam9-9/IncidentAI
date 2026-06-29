"""
Tests for the LangGraph investigation workflow.

Run with:  pytest tests/ -v
"""

from __future__ import annotations

import pytest

from app.agents.registry import agent_registry, PIPELINE_ORDER
from app.services.investigation_executor import InvestigationExecutor
from app.workflows.investigation_workflow import build_investigation_workflow
from app.workflows.state import InvestigationState


# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def executor() -> InvestigationExecutor:
    return InvestigationExecutor()


@pytest.fixture
def sample_payload() -> dict:
    return {
        "investigation_id":    "test-inv-001",
        "incident_id":         "test-inc-001",
        "incident_title":      "Payment service timeout spike",
        "incident_description": "Users unable to complete payments. Timeouts to Stripe gateway.",
        "severity":            "HIGH",
        "service_name":        "payment-service",
    }


@pytest.fixture
def db_payload() -> dict:
    return {
        "investigation_id":    "test-inv-db",
        "incident_id":         "test-inc-db",
        "incident_title":      "Database connection pool exhausted",
        "incident_description": "All backend instances reporting pool timeout errors.",
        "severity":            "CRITICAL",
        "service_name":        "backend",
    }


# ── agent registry tests ───────────────────────────────────────────────────────

class TestAgentRegistry:
    def test_all_agents_registered(self):
        for name in PIPELINE_ORDER:
            agent = agent_registry.get(name)
            assert agent is not None, f"Agent '{name}' missing from registry"
            assert agent.name == name

    def test_get_unknown_agent_raises(self):
        with pytest.raises(KeyError, match="Agent not found"):
            agent_registry.get("nonexistent_agent")

    def test_list_agents_returns_all(self):
        agents = agent_registry.list_agents()
        assert len(agents) == len(PIPELINE_ORDER)
        names = [a["name"] for a in agents]
        assert names == PIPELINE_ORDER

    def test_agents_have_descriptions(self):
        for a in agent_registry.list_agents():
            assert a["description"], f"Agent '{a['name']}' has no description"


# ── workflow structure tests ───────────────────────────────────────────────────

class TestWorkflowStructure:
    def test_workflow_compiles(self):
        wf = build_investigation_workflow().compile()
        assert wf is not None

    def test_executor_workflow_definition(self):
        executor = InvestigationExecutor()
        defn = executor.get_workflow_definition()
        assert defn["name"] == "investigation_pipeline"
        assert defn["nodes"] == PIPELINE_ORDER
        assert len(defn["edges"]) == len(PIPELINE_ORDER)


# ── synchronous execution tests ───────────────────────────────────────────────

class TestSynchronousExecution:
    def test_execute_returns_state(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        assert isinstance(result, dict)

    def test_all_agents_ran(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        completed = result.get("completed_agents", [])
        for agent_name in PIPELINE_ORDER:
            assert agent_name in completed, f"Agent '{agent_name}' did not complete"

    def test_findings_accumulated(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        findings = result.get("findings", [])
        # One finding per agent (6 total, minus any errors)
        assert len(findings) == len(PIPELINE_ORDER)

    def test_findings_have_required_fields(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        for finding in result.get("findings", []):
            assert "agent_name"       in finding
            assert "finding"          in finding
            assert "confidence_score" in finding
            assert "timestamp"        in finding
            assert "duration_ms"      in finding
            assert 0.0 <= finding["confidence_score"] <= 1.0

    def test_incident_analysis_produced(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        ia = result.get("incident_analysis")
        assert ia is not None
        assert "summary"      in ia
        assert "incident_type" in ia
        assert "confidence"   in ia
        assert 0.0 <= ia["confidence"] <= 1.0

    def test_log_analysis_produced(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        la = result.get("log_analysis")
        assert la is not None
        assert "error_patterns"    in la
        assert "error_rate_pct"    in la
        assert "anomalous_services" in la

    def test_metrics_analysis_produced(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        ma = result.get("metrics_analysis")
        assert ma is not None
        assert "anomalies"  in ma
        assert "confidence" in ma

    def test_root_cause_analysis_produced(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        rca = result.get("root_cause_analysis")
        assert rca is not None
        assert "primary_cause"        in rca
        assert "contributing_factors" in rca
        assert "evidence_chain"       in rca
        assert "confidence"           in rca
        assert len(rca["contributing_factors"]) > 0

    def test_recommendations_produced(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        recs = result.get("recommendations", [])
        assert len(recs) >= 2

    def test_recommendations_have_priorities(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        valid_priorities = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
        for rec in result.get("recommendations", []):
            assert rec.get("priority") in valid_priorities, f"Invalid priority: {rec.get('priority')}"
            assert rec.get("title")
            assert rec.get("action_items")

    def test_rca_report_produced(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        report = result.get("rca_report")
        assert report is not None
        assert "executive_summary" in report
        assert "root_cause"        in report
        assert "impact"            in report
        assert "generated_at"      in report

    def test_completed_at_set(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        assert result.get("completed_at") is not None

    def test_errors_list_exists(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        # errors list should exist (may be empty for happy path)
        assert "errors" in result

    def test_no_errors_in_happy_path(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        assert result.get("errors", []) == []


# ── scenario detection tests ──────────────────────────────────────────────────

class TestScenarioDetection:
    def test_database_scenario_detected(self, executor, db_payload):
        result = executor.execute(db_payload)
        ia = result.get("incident_analysis", {})
        assert ia.get("incident_type") == "database_failure"

    def test_payment_scenario_detected(self, executor, sample_payload):
        result = executor.execute(sample_payload)
        ia = result.get("incident_analysis", {})
        assert ia.get("incident_type") == "business_critical_service_degradation"

    def test_critical_severity_has_higher_confidence(self, executor, db_payload, sample_payload):
        critical_result = executor.execute(db_payload)     # CRITICAL
        high_result     = executor.execute(sample_payload) # HIGH
        critical_conf = critical_result.get("incident_analysis", {}).get("confidence", 0)
        high_conf     = high_result.get("incident_analysis", {}).get("confidence", 0)
        assert critical_conf >= high_conf


# ── async execution tests ─────────────────────────────────────────────────────

class TestAsyncExecution:
    @pytest.mark.asyncio
    async def test_async_execute_returns_state(self, executor, sample_payload):
        result = await executor.async_execute(sample_payload)
        assert isinstance(result, dict)
        assert result.get("completed_agents") is not None

    @pytest.mark.asyncio
    async def test_async_all_agents_ran(self, executor, sample_payload):
        payload = {**sample_payload, "investigation_id": "async-test-001"}
        result = await executor.async_execute(payload)
        for name in PIPELINE_ORDER:
            assert name in result.get("completed_agents", [])


# ── progress tracking tests ───────────────────────────────────────────────────

class TestProgressTracking:
    def test_progress_tracked_after_sync_execute(self, executor, sample_payload):
        payload = {**sample_payload, "investigation_id": "progress-test-001"}
        executor.execute(payload)
        progress = executor.get_progress("progress-test-001")
        assert progress is not None
        assert progress["status"] == "COMPLETED"

    def test_progress_not_found_for_unknown(self, executor):
        progress = executor.get_progress("nonexistent-id-xyz")
        assert progress is None

    @pytest.mark.asyncio
    async def test_async_progress_tracked(self, executor, sample_payload):
        payload = {**sample_payload, "investigation_id": "async-progress-001"}
        await executor.async_execute(payload)
        progress = executor.get_progress("async-progress-001")
        assert progress is not None
        assert progress["status"] == "COMPLETED"


# ── individual agent tests ────────────────────────────────────────────────────

class TestIndividualAgents:
    def _base_state(self, **overrides) -> dict:
        state: dict = {
            "investigation_id":    "unit-test",
            "incident_id":         "unit-inc",
            "incident_title":      "Memory leak detected in backend service",
            "incident_description": "OOM errors in production",
            "severity":            "HIGH",
            "service_name":        "backend",
            "findings":            [],
            "errors":              [],
            "completed_agents":    [],
        }
        state.update(overrides)
        return state

    def test_incident_analyzer_returns_partial_state(self):
        agent  = agent_registry.get("incident_analyzer")
        result = agent.run(self._base_state())
        assert "incident_analysis" in result
        assert "findings"          in result
        assert "current_agent"     in result
        assert result["current_agent"] == "incident_analyzer"

    def test_log_analyzer_returns_partial_state(self):
        agent  = agent_registry.get("log_analyzer")
        result = agent.run(self._base_state(service_name="backend"))
        assert "log_analysis" in result
        assert result["log_analysis"]["error_patterns"]

    def test_metrics_analyzer_returns_partial_state(self):
        agent  = agent_registry.get("metrics_analyzer")
        result = agent.run(self._base_state(service_name="backend"))
        assert "metrics_analysis" in result
        assert result["metrics_analysis"]["anomalies"]

    def test_root_cause_uses_upstream_evidence(self):
        agent = agent_registry.get("root_cause_analyzer")
        state = self._base_state(
            incident_analysis={
                "incident_type": "memory",
                "affected_components": ["jvm-heap"],
                "summary": "Memory exhaustion",
                "confidence": 0.88,
            },
            log_analysis={
                "error_patterns": ["OutOfMemoryError"],
                "error_rate_pct": 21.7,
                "anomalous_services": ["backend"],
                "summary": "OOM errors detected",
                "confidence": 0.82,
            },
            metrics_analysis={
                "anomalies": [{"metric": "memory_usage_pct", "change_pct": 58}],
                "summary": "Memory spike",
                "confidence": 0.90,
            },
        )
        result = agent.run(state)
        rca = result.get("root_cause_analysis", {})
        assert len(rca.get("evidence_chain", [])) > 0

    def test_recommendation_generator_produces_items(self):
        agent = agent_registry.get("recommendation_generator")
        state = self._base_state(
            root_cause_analysis={
                "primary_cause": "Memory leak in caching layer",
                "contributing_factors": ["No eviction policy"],
                "confidence": 0.82,
            },
            incident_analysis={"incident_type": "memory"},
            metrics_analysis={"anomalies": []},
        )
        result = agent.run(state)
        recs = result.get("recommendations", [])
        assert len(recs) >= 1
        assert all(r.get("priority") in {"CRITICAL","HIGH","MEDIUM","LOW"} for r in recs)

    def test_report_generator_sets_completed_at(self):
        agent = agent_registry.get("report_generator")
        state = self._base_state(
            incident_analysis={"incident_type": "memory", "affected_components": ["backend"], "summary": "x", "confidence": 0.8},
            log_analysis={"error_rate_pct": 20, "first_error_at": None, "summary": "y", "confidence": 0.7},
            metrics_analysis={"anomalies": [], "latency_spike": None, "summary": "z", "confidence": 0.75},
            root_cause_analysis={"primary_cause": "Memory leak", "contributing_factors": []},
            recommendations=[{"priority": "HIGH", "title": "Fix it", "description": "", "action_items": [], "estimated_effort": "hours", "confidence": 0.8}],
        )
        result = agent.run(state)
        assert "rca_report"   in result
        assert "completed_at" in result
        report = result["rca_report"]
        assert "executive_summary" in report
        assert "generated_at"      in report
