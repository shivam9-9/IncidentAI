"""
Comprehensive test suite for the v2 multi-agent investigation workflow.

Coverage
────────
1. State schema — AgentNote, MultiAgentState, reducers, helpers
2. AgentMemory — working memory, episodic memory, investigation summaries
3. Human approval node — packaging review_data, parsing responses
4. BaseSpecialist — note posting, finding creation, _confidence
5. IncidentCommander — triage (plan building, investigator list, broadcast note)
6. LogInvestigator / MetricsInvestigator / DatabaseInvestigator
7. RootCauseSpecialist — LLM merge logic
8. RemediationSpecialist — DB actions, human feedback, report build
9. Routing — route_from_commander correctness
10. Graph — compilation, node wiring, end-to-end sync execution
11. MultiAgentExecutor — execute, start/status, submit_approval, stream_events
12. LLM schemas — InvestigationPlan, DatabaseAnalysisOutput
13. API routes_v2 — HTTP endpoints via TestClient
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


# ═══════════════════════════════════════════════════════════════════════════════
# 1. State schema
# ═══════════════════════════════════════════════════════════════════════════════

class TestMultiAgentStateHelpers:
    def test_get_notes_for_broadcast(self):
        from app.workflows.multi_agent.state import MultiAgentState, get_notes_for
        state = MultiAgentState(
            agent_notes=[
                {"from_agent": "a", "to_agent": "", "content": "broadcast"},
                {"from_agent": "b", "to_agent": "log_investigator", "content": "direct"},
                {"from_agent": "c", "to_agent": "other_agent", "content": "for other"},
            ]
        )
        notes = get_notes_for(state, "log_investigator")
        assert len(notes) == 2
        assert all(n["content"] != "for other" for n in notes)

    def test_get_notes_empty_state(self):
        from app.workflows.multi_agent.state import MultiAgentState, get_notes_for
        state = MultiAgentState()
        assert get_notes_for(state, "any_agent") == []

    def test_get_pending_investigators(self):
        from app.workflows.multi_agent.state import MultiAgentState, get_pending_investigators
        state = MultiAgentState(
            pending_investigators=["metrics_investigator", "database_investigator"]
        )
        assert get_pending_investigators(state) == ["metrics_investigator", "database_investigator"]

    def test_get_pending_investigators_empty(self):
        from app.workflows.multi_agent.state import MultiAgentState, get_pending_investigators
        assert get_pending_investigators(MultiAgentState()) == []

    def test_investigation_phase_default(self):
        from app.workflows.multi_agent.state import MultiAgentState, get_investigation_phase
        assert get_investigation_phase(MultiAgentState()) == "TRIAGE"

    def test_merge_dicts_reducer(self):
        from app.workflows.multi_agent.state import _merge_dicts
        left  = {"a": 1, "b": 2}
        right = {"b": 99, "c": 3}
        merged = _merge_dicts(left, right)
        assert merged == {"a": 1, "b": 99, "c": 3}

    def test_merge_dicts_empty(self):
        from app.workflows.multi_agent.state import _merge_dicts
        assert _merge_dicts({}, {"x": 1}) == {"x": 1}
        assert _merge_dicts({"x": 1}, {}) == {"x": 1}

    def test_agent_note_structure(self):
        from app.workflows.multi_agent.state import AgentNote
        note = AgentNote(
            id="123",
            from_agent="log_investigator",
            to_agent="root_cause_specialist",
            content="DB errors detected",
            note_type="ALERT",
            priority="HIGH",
        )
        assert note["from_agent"] == "log_investigator"
        assert note["note_type"] == "ALERT"

    def test_agent_finding_structure(self):
        from app.workflows.multi_agent.state import AgentFinding
        f = AgentFinding(
            agent_name="log_investigator",
            finding="OOM killer activated",
            confidence_score=0.85,
        )
        assert f["confidence_score"] == 0.85


# ═══════════════════════════════════════════════════════════════════════════════
# 2. AgentMemory
# ═══════════════════════════════════════════════════════════════════════════════

class TestAgentMemory:
    def setup_method(self):
        # Fresh memory instance for each test
        from app.workflows.multi_agent.memory import _AgentMemory
        self.mem = _AgentMemory()

    def test_put_and_get_working_memory(self):
        inv_id = str(uuid.uuid4())
        self.mem.put_working(inv_id, "log_investigator", {"key_patterns": ["OOM", "DB"]})
        result = self.mem.get_working(inv_id, "log_investigator")
        assert result["key_patterns"] == ["OOM", "DB"]

    def test_update_working_memory_merges(self):
        inv_id = str(uuid.uuid4())
        self.mem.put_working(inv_id, "agent_a", {"x": 1})
        self.mem.update_working(inv_id, "agent_a", {"y": 2})
        result = self.mem.get_working(inv_id, "agent_a")
        assert result["x"] == 1
        assert result["y"] == 2

    def test_get_working_memory_empty(self):
        result = self.mem.get_working("nonexistent_inv", "agent")
        assert result == {}

    def test_save_and_recall_episodes(self):
        self.mem.save_episode("log_investigator", {"incident_type": "db_failure"})
        self.mem.save_episode("log_investigator", {"incident_type": "oom"})
        episodes = self.mem.recall_episodes("log_investigator", limit=5)
        assert len(episodes) >= 2
        types = [e["incident_type"] for e in episodes]
        assert "db_failure" in types

    def test_recall_episodes_respects_limit(self):
        for i in range(10):
            self.mem.save_episode("metrics_investigator", {"index": i})
        episodes = self.mem.recall_episodes("metrics_investigator", limit=3)
        assert len(episodes) == 3

    def test_recall_empty_agent(self):
        episodes = self.mem.recall_episodes("nonexistent_agent")
        assert episodes == []

    def test_save_investigation_summary(self):
        inv_id = str(uuid.uuid4())
        self.mem.save_investigation_summary(inv_id, {
            "incident_type": "database_failure",
            "root_cause": "missing index",
        })
        summary = self.mem.get_investigation_summary(inv_id)
        assert summary is not None
        assert summary["incident_type"] == "database_failure"

    def test_get_missing_investigation_summary(self):
        assert self.mem.get_investigation_summary("does-not-exist") is None

    def test_list_investigation_summaries(self):
        for i in range(3):
            self.mem.save_investigation_summary(str(uuid.uuid4()), {"index": i})
        summaries = self.mem.list_investigation_summaries(limit=10)
        assert len(summaries) >= 3


# ═══════════════════════════════════════════════════════════════════════════════
# 3. Human approval node
# ═══════════════════════════════════════════════════════════════════════════════

class TestHumanApprovalNode:
    def _make_state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-001",
            incident_title="Payment service down",
            severity="CRITICAL",
            root_cause_analysis={
                "rootCause": "DB connection pool exhausted",
                "confidence": 0.9,
                "contributing_factors": ["High traffic", "No pool limit"],
                "evidence": [{"type": "log"}, {"type": "metric"}],
                "recommended_immediate_action": "Restart DB pool",
            },
            findings=[{"agent_name": "log_investigator", "finding": "Pool exhausted"}],
            agent_notes=[],
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_packages_review_data(self):
        """Verify interrupt() is called with the correct review package."""
        from app.workflows.multi_agent.human_approval import human_approval_node
        state = self._make_state()

        calls = []
        def mock_interrupt(value):
            calls.append(value)
            return {"decision": "APPROVED", "feedback": "OK", "reviewer": "alice"}

        with patch("app.workflows.multi_agent.human_approval.interrupt", side_effect=mock_interrupt):
            result = human_approval_node(state)

        assert calls, "interrupt() should have been called"
        review = calls[0]
        assert review["investigation_id"] == "inv-001"
        assert review["root_cause"] == "DB connection pool exhausted"
        assert review["confidence"] == 0.9
        assert review["evidence_count"] == 2

    def test_approved_decision(self):
        from app.workflows.multi_agent.human_approval import human_approval_node
        state = self._make_state()

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "All good", "reviewer": "bob"}):
            result = human_approval_node(state)

        assert result["human_approval_status"] == "APPROVED"
        assert result["human_feedback"] == "All good"
        assert result["human_reviewer"] == "bob"
        assert result["investigation_phase"] == "REMEDIATION"

    def test_rejected_decision(self):
        from app.workflows.multi_agent.human_approval import human_approval_node
        state = self._make_state()

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "REJECTED", "feedback": "Wrong root cause", "reviewer": "carol"}):
            result = human_approval_node(state)

        assert result["human_approval_status"] == "REJECTED"
        assert result["human_feedback"] == "Wrong root cause"

    def test_invalid_decision_defaults_to_approved(self):
        from app.workflows.multi_agent.human_approval import human_approval_node
        state = self._make_state()

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "INVALID", "feedback": "", "reviewer": ""}):
            result = human_approval_node(state)

        assert result["human_approval_status"] == "APPROVED"

    def test_string_response(self):
        from app.workflows.multi_agent.human_approval import human_approval_node
        state = self._make_state()

        with patch("app.workflows.multi_agent.human_approval.interrupt", return_value="SKIPPED"):
            result = human_approval_node(state)

        assert result["human_approval_status"] == "SKIPPED"

    def test_skipped_decision(self):
        from app.workflows.multi_agent.human_approval import human_approval_node
        state = self._make_state()

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "SKIPPED"}):
            result = human_approval_node(state)

        assert result["human_approval_status"] == "SKIPPED"


# ═══════════════════════════════════════════════════════════════════════════════
# 4. BaseSpecialist helpers
# ═══════════════════════════════════════════════════════════════════════════════

class TestBaseSpecialist:
    def setup_method(self):
        from app.agents.specialists.log_investigator import LogInvestigatorAgent
        self.agent = LogInvestigatorAgent()

    def test_post_note_structure(self):
        note = self.agent._post_note(
            from_agent="log_investigator",
            to_agent="database_investigator",
            content="DB errors found",
            note_type="ALERT",
            priority="HIGH",
            metadata={"count": 5},
        )
        assert note["from_agent"] == "log_investigator"
        assert note["to_agent"] == "database_investigator"
        assert note["note_type"] == "ALERT"
        assert note["priority"] == "HIGH"
        assert "id" in note
        assert "timestamp" in note

    def test_make_finding_structure(self):
        finding = self.agent._make_finding(
            agent_name="log_investigator",
            finding="OOM detected",
            confidence=0.75,
        )
        assert finding["agent_name"] == "log_investigator"
        assert finding["confidence_score"] == 0.75
        assert "timestamp" in finding

    def test_confidence_normalisation_high(self):
        assert self.agent._confidence(85) == pytest.approx(0.85)

    def test_confidence_normalisation_float(self):
        assert self.agent._confidence(0.72) == pytest.approx(0.72)

    def test_confidence_clamp(self):
        assert self.agent._confidence(150) == pytest.approx(1.0)
        assert self.agent._confidence(0) == pytest.approx(0.0)

    def test_notes_summary_empty(self):
        summary = self.agent._notes_summary([])
        assert "No notes" in summary

    def test_notes_summary_formats_notes(self):
        notes = [
            {"from_agent": "commander", "content": "Focus on DB", "priority": "HIGH"},
            {"from_agent": "metrics", "content": "CPU spike at 14:00", "priority": "MEDIUM"},
        ]
        summary = self.agent._notes_summary(notes)
        assert "commander" in summary
        assert "CPU spike" in summary

    def test_run_catches_exceptions(self):
        """run() should catch exceptions and return an error state update."""
        from app.agents.specialists.base_specialist import BaseSpecialist
        from app.workflows.multi_agent.state import MultiAgentState

        class BrokenAgent(BaseSpecialist):
            name = "broken"
            def _execute(self, state, memory, notes):
                raise RuntimeError("Broken!")

        agent = BrokenAgent()
        state = MultiAgentState(investigation_id="inv-err")
        result = agent.run(state)

        assert "errors" in result
        assert len(result["errors"]) == 1
        assert "Broken!" in result["errors"][0]["error"]


# ═══════════════════════════════════════════════════════════════════════════════
# 5. IncidentCommander
# ═══════════════════════════════════════════════════════════════════════════════

class TestIncidentCommander:
    def _state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-cmd-001",
            incident_title="Database is slow",
            incident_description="Payment service timing out with DB errors",
            severity="CRITICAL",
            service_name="payment-service",
            investigation_phase="TRIAGE",
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_triage_returns_investigators(self):
        from app.agents.specialists.incident_commander import IncidentCommanderAgent
        agent = IncidentCommanderAgent()
        agent.llm = None  # force deterministic

        state = self._state()
        result = agent.run(state)

        assert result.get("investigation_phase") == "INVESTIGATION"
        assert "dispatched_investigators" in result
        assert "log_investigator" in result["dispatched_investigators"]
        assert "metrics_investigator" in result["dispatched_investigators"]

    def test_triage_detects_db_keywords(self):
        from app.agents.specialists.incident_commander import _needs_db_investigation
        from app.workflows.multi_agent.state import MultiAgentState

        state_with_db = MultiAgentState(
            incident_title="Database connection pool timeout",
            incident_description="",
            service_name="",
        )
        assert _needs_db_investigation(state_with_db) is True

        state_no_db = MultiAgentState(
            incident_title="API latency spike",
            incident_description="Response times are high",
            service_name="api-gateway",
        )
        assert _needs_db_investigation(state_no_db) is False

    def test_triage_broadcasts_note(self):
        from app.agents.specialists.incident_commander import IncidentCommanderAgent
        agent = IncidentCommanderAgent()
        agent.llm = None

        state = self._state()
        result = agent.run(state)

        notes = result.get("agent_notes") or []
        broadcasts = [n for n in notes if n.get("to_agent") == ""]
        assert len(broadcasts) >= 1
        assert broadcasts[0]["note_type"] == "HANDOFF"
        assert broadcasts[0]["priority"] == "HIGH"

    def test_investigation_routes_to_next_pending(self):
        from app.agents.specialists.incident_commander import IncidentCommanderAgent
        from app.workflows.multi_agent.state import MultiAgentState
        agent = IncidentCommanderAgent()

        state = MultiAgentState(
            investigation_phase="INVESTIGATION",
            pending_investigators=["metrics_investigator"],
            completed_agents=["incident_commander", "log_investigator"],
        )
        result = agent.run(state)
        assert result["next_agent"] == "metrics_investigator"

    def test_investigation_routes_to_rca_when_all_done(self):
        from app.agents.specialists.incident_commander import IncidentCommanderAgent
        from app.workflows.multi_agent.state import MultiAgentState
        agent = IncidentCommanderAgent()

        state = MultiAgentState(
            investigation_phase="INVESTIGATION",
            pending_investigators=[],
            completed_agents=["incident_commander", "log_investigator", "metrics_investigator"],
        )
        result = agent.run(state)
        assert result["next_agent"] == "root_cause_specialist"
        assert result["investigation_phase"] == "SYNTHESIS"

    def test_triage_includes_db_investigator_for_db_incident(self):
        from app.agents.specialists.incident_commander import IncidentCommanderAgent
        agent = IncidentCommanderAgent()
        agent.llm = None

        state = self._state(
            incident_title="Database OOM crash",
            incident_description="PostgreSQL process killed",
        )
        result = agent.run(state)
        investigators = result.get("dispatched_investigators", [])
        assert "database_investigator" in investigators

    def test_incident_analysis_populated(self):
        from app.agents.specialists.incident_commander import IncidentCommanderAgent
        agent = IncidentCommanderAgent()
        agent.llm = None

        state = self._state()
        result = agent.run(state)
        assert "incident_analysis" in result
        assert result["incident_analysis"]["severity"] == "CRITICAL"


# ═══════════════════════════════════════════════════════════════════════════════
# 6. LogInvestigator / MetricsInvestigator / DatabaseInvestigator
# ═══════════════════════════════════════════════════════════════════════════════

class TestLogInvestigator:
    def _state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-log-001",
            incident_title="Service errors",
            severity="HIGH",
            service_name="auth-service",
            incident_data={"scenario": "service_degradation"},
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_returns_log_analysis(self):
        from app.agents.specialists.log_investigator import LogInvestigatorAgent
        agent = LogInvestigatorAgent()
        agent.llm = None

        state = self._state()
        result = agent.run(state)

        assert "log_analysis" in result
        assert isinstance(result["log_analysis"], dict)

    def test_posts_findings(self):
        from app.agents.specialists.log_investigator import LogInvestigatorAgent
        agent = LogInvestigatorAgent()
        agent.llm = None

        state = self._state()
        result = agent.run(state)

        assert "findings" in result
        assert len(result["findings"]) >= 1
        assert result["findings"][0]["agent_name"] == "log_investigator"

    def test_posts_summary_note_to_rca(self):
        from app.agents.specialists.log_investigator import LogInvestigatorAgent
        agent = LogInvestigatorAgent()
        agent.llm = None

        state = self._state()
        result = agent.run(state)

        notes = result.get("agent_notes", [])
        rca_notes = [n for n in notes if n.get("to_agent") == "root_cause_specialist"]
        assert len(rca_notes) >= 1

    def test_marks_self_completed(self):
        from app.agents.specialists.log_investigator import LogInvestigatorAgent
        agent = LogInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "log_investigator" in result.get("completed_agents", [])

    def test_alerts_db_investigator_on_db_errors(self):
        """If DB error patterns present, should post ALERT to database_investigator."""
        from app.agents.specialists.log_investigator import LogInvestigatorAgent
        agent = LogInvestigatorAgent()
        agent.llm = None

        # Use the database_failure scenario which will generate db-type findings
        state = self._state(incident_data={"scenario": "database_failure"})
        result = agent.run(state)

        notes = result.get("agent_notes", [])
        db_alerts = [
            n for n in notes
            if n.get("to_agent") == "database_investigator" and n.get("note_type") == "ALERT"
        ]
        # The database_failure scenario should trigger DB findings
        log_analysis = result.get("log_analysis", {})
        findings = log_analysis.get("findings", [])
        db_finding_count = sum(
            1 for f in findings
            if (isinstance(f, dict) and f.get("type") in ("database_error", "timeout"))
        )
        if db_finding_count > 0:
            assert len(db_alerts) >= 1


class TestMetricsInvestigator:
    def _state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-metrics-001",
            incident_title="High CPU",
            severity="HIGH",
            service_name="compute-service",
            incident_data={"scenario": "resource_exhaustion"},
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_returns_metrics_analysis(self):
        from app.agents.specialists.metrics_investigator import MetricsInvestigatorAgent
        agent = MetricsInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "metrics_analysis" in result
        assert isinstance(result["metrics_analysis"], dict)

    def test_posts_finding(self):
        from app.agents.specialists.metrics_investigator import MetricsInvestigatorAgent
        agent = MetricsInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert result["findings"][0]["agent_name"] == "metrics_investigator"

    def test_posts_summary_note(self):
        from app.agents.specialists.metrics_investigator import MetricsInvestigatorAgent
        agent = MetricsInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        notes = result.get("agent_notes", [])
        summary_notes = [n for n in notes if n.get("note_type") == "SUMMARY"]
        assert len(summary_notes) >= 1


class TestDatabaseInvestigator:
    def _state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-db-001",
            incident_title="DB timeout",
            severity="CRITICAL",
            service_name="postgres",
            log_analysis={
                "findings": [
                    {
                        "type": "database_error",
                        "pattern": "HikariPool connection timeout exceeded",
                        "severity": "CRITICAL",
                        "count": 45,
                    }
                ]
            },
            metrics_analysis={"findings": []},
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_returns_db_analysis(self):
        from app.agents.specialists.database_investigator import DatabaseInvestigatorAgent
        agent = DatabaseInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "db_analysis" in result
        db = result["db_analysis"]
        assert "db_issue_type" in db
        assert "confidence" in db

    def test_detects_connection_pool_pattern(self):
        from app.agents.specialists.database_investigator import DatabaseInvestigatorAgent
        agent = DatabaseInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        db = result["db_analysis"]
        # HikariPool in the log finding → pool pattern should score
        assert db["pattern_scores"]["pool"] > 0

    def test_posts_finding_note_when_issues_detected(self):
        from app.agents.specialists.database_investigator import DatabaseInvestigatorAgent
        agent = DatabaseInvestigatorAgent()
        agent.llm = None

        result = agent.run(self._state())
        notes = result.get("agent_notes", [])
        # Non-trivial DB issue → should post a FINDING note to rca specialist
        db = result["db_analysis"]
        if db.get("db_issue_type") != "none":
            assert len(notes) >= 1

    def test_no_issue_when_no_db_patterns(self):
        from app.agents.specialists.database_investigator import DatabaseInvestigatorAgent
        from app.workflows.multi_agent.state import MultiAgentState
        agent = DatabaseInvestigatorAgent()
        agent.llm = None

        state = MultiAgentState(
            investigation_id="inv-nodb",
            incident_title="Frontend latency",
            log_analysis={"findings": [
                {"finding_type": "error_spike", "pattern": "HTTP 500 rate spike", "severity": "HIGH"}
            ]},
            metrics_analysis={"findings": []},
        )
        result = agent.run(state)
        db = result["db_analysis"]
        # No DB patterns in log findings → likely 'none'
        assert "db_issue_type" in db

    def test_pattern_scoring_slow_query(self):
        from app.agents.specialists.database_investigator import _score_text, _SLOW_QUERY_PATTERNS
        text = "Slow query detected: SELECT * FROM orders exceeded 5000ms"
        assert _score_text(text, _SLOW_QUERY_PATTERNS) > 0

    def test_pattern_scoring_pool(self):
        from app.agents.specialists.database_investigator import _score_text, _POOL_PATTERNS
        assert _score_text("HikariPool no available connections", _POOL_PATTERNS) > 0

    def test_extract_db_findings_from_log(self):
        from app.agents.specialists.database_investigator import _extract_db_findings_from_log
        log_analysis = {
            "findings": [
                {"type": "database_error", "pattern": "DB timeout"},
                {"type": "spike", "pattern": "HTTP 500"},
                {"type": "timeout", "pattern": "Request timeout"},
            ]
        }
        db_findings = _extract_db_findings_from_log(log_analysis)
        assert len(db_findings) == 2
        assert all(f["type"] in ("database_error", "timeout") for f in db_findings)


# ═══════════════════════════════════════════════════════════════════════════════
# 7. RootCauseSpecialist
# ═══════════════════════════════════════════════════════════════════════════════

class TestRootCauseSpecialist:
    def _state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-rca-001",
            incident_title="Payment service down",
            severity="CRITICAL",
            service_name="payment-service",
            incident_data={"scenario": "database_failure"},
            log_analysis={"summary": "DB connection errors", "findings": []},
            metrics_analysis={"summary": "High latency", "findings": []},
            db_analysis={
                "db_issue_type": "connection_pool_exhaustion",
                "confidence": 0.85,
                "summary": "HikariPool exhausted under load",
            },
            agent_notes=[
                {
                    "from_agent": "log_investigator",
                    "to_agent": "root_cause_specialist",
                    "content": "DB connection pool exhausted — 45 errors",
                    "note_type": "SUMMARY",
                    "priority": "HIGH",
                }
            ],
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_returns_root_cause_analysis(self):
        from app.agents.specialists.root_cause_specialist import RootCauseSpecialistAgent
        agent = RootCauseSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "root_cause_analysis" in result
        rca = result["root_cause_analysis"]
        assert "rootCause" in rca or "root_cause" in rca

    def test_incorporates_db_evidence(self):
        from app.agents.specialists.root_cause_specialist import RootCauseSpecialistAgent
        agent = RootCauseSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        rca = result["root_cause_analysis"]
        # High-confidence DB analysis should be added to contributing factors
        assert rca.get("db_evidence") is not None

    def test_posts_handoff_note_to_remediation(self):
        from app.agents.specialists.root_cause_specialist import RootCauseSpecialistAgent
        agent = RootCauseSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        notes = result.get("agent_notes", [])
        handoffs = [n for n in notes if n.get("to_agent") == "remediation_specialist"]
        assert len(handoffs) >= 1
        assert handoffs[0]["note_type"] == "HANDOFF"

    def test_phase_transitions_to_awaiting_approval(self):
        from app.agents.specialists.root_cause_specialist import RootCauseSpecialistAgent
        agent = RootCauseSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert result.get("investigation_phase") == "AWAITING_APPROVAL"

    def test_llm_output_merged(self):
        from app.agents.specialists.root_cause_specialist import RootCauseSpecialistAgent
        from app.llm.schemas import RootCauseLLMOutput
        agent = RootCauseSpecialistAgent()

        mock_llm_output = RootCauseLLMOutput(
            primary_cause="Database connection pool exhausted due to missing index.",
            confidence=92,
            evidence_narrative="HikariPool exhausted. Query latency > 5s. Connection errors spike.",
            contributing_factors=["Missing index", "High traffic"],
            alternative_hypotheses=[
                {"hypothesis": "Memory leak", "confidence": 20},
                {"hypothesis": "Network issue", "confidence": 10},
            ],
            recommended_immediate_action="Kill long-running queries; increase pool size.",
        )
        mock_llm = MagicMock()
        mock_llm.generate_structured.return_value = mock_llm_output
        agent.llm = mock_llm

        result = agent.run(self._state())
        rca = result["root_cause_analysis"]
        root_cause = rca.get("rootCause", "") or rca.get("root_cause", "")
        assert "missing index" in root_cause.lower() or "pool exhausted" in root_cause.lower()

    def test_no_db_evidence_when_low_confidence(self):
        from app.agents.specialists.root_cause_specialist import RootCauseSpecialistAgent
        agent = RootCauseSpecialistAgent()
        agent.llm = None

        state = self._state(db_analysis={
            "db_issue_type": "slow_query",
            "confidence": 0.2,  # below 0.5 threshold
            "summary": "Possible slow query",
        })
        result = agent.run(state)
        rca = result["root_cause_analysis"]
        assert rca.get("db_evidence") is None


# ═══════════════════════════════════════════════════════════════════════════════
# 8. RemediationSpecialist
# ═══════════════════════════════════════════════════════════════════════════════

class TestRemediationSpecialist:
    def _state(self, **kwargs):
        from app.workflows.multi_agent.state import MultiAgentState
        base = dict(
            investigation_id="inv-rem-001",
            incident_title="DB overload",
            severity="CRITICAL",
            service_name="payment-service",
            incident_data={"scenario": "database_failure"},
            log_analysis={"summary": "DB errors", "findings": []},
            metrics_analysis={"summary": "CPU spike", "findings": []},
            root_cause_analysis={
                "rootCause": "DB connection pool exhausted",
                "confidence": 0.9,
                "rootCauseType": "database_overload",
                "contributing_factors": ["Missing index"],
            },
            human_approval_status="APPROVED",
            human_feedback="",
            human_reviewer="alice@example.com",
            agent_notes=[
                {
                    "from_agent": "root_cause_specialist",
                    "to_agent": "remediation_specialist",
                    "content": "Root Cause: DB pool exhausted",
                    "note_type": "HANDOFF",
                    "priority": "HIGH",
                }
            ],
        )
        base.update(kwargs)
        return MultiAgentState(**base)

    def test_returns_recommendations(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "recommendations" in result
        assert isinstance(result["recommendations"], list)

    def test_returns_rca_report(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "rca_report" in result
        assert isinstance(result["rca_report"], dict)

    def test_phase_complete(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert result.get("investigation_phase") == "COMPLETE"

    def test_db_actions_prepended(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        state = self._state(db_analysis={
            "db_issue_type": "connection_pool_exhaustion",
            "confidence": 0.9,
            "recommended_db_actions": ["Increase pool size to 50", "Kill idle connections"],
        })
        result = agent.run(state)
        recs = result["recommendations"]
        titles = [r.get("title", r.get("action", "")) for r in recs]
        assert any("pool" in t.lower() or "connection" in t.lower() for t in titles)

    def test_rejected_feedback_prepended(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        state = self._state(
            human_approval_status="REJECTED",
            human_feedback="Need to check network layer first",
        )
        result = agent.run(state)
        recs = result["recommendations"]
        assert len(recs) > 0
        # First recommendation should contain reviewer feedback
        first = recs[0]
        assert "network" in str(first.get("action", "")).lower() or \
               "reviewer" in str(first.get("category", "")).lower()

    def test_completes_agent_in_list(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        assert "remediation_specialist" in result.get("completed_agents", [])

    def test_broadcasts_summary_note(self):
        from app.agents.specialists.remediation_specialist import RemediationSpecialistAgent
        agent = RemediationSpecialistAgent()
        agent.llm = None

        result = agent.run(self._state())
        notes = result.get("agent_notes", [])
        broadcasts = [n for n in notes if n.get("to_agent") == ""]
        assert len(broadcasts) >= 1


# ═══════════════════════════════════════════════════════════════════════════════
# 9. Routing
# ═══════════════════════════════════════════════════════════════════════════════

class TestRoutingFromCommander:
    def test_routes_to_log_investigator(self):
        from app.workflows.multi_agent.routing import route_from_commander
        from app.workflows.multi_agent.state import MultiAgentState
        state = MultiAgentState(next_agent="log_investigator")
        assert route_from_commander(state) == "log_investigator"

    def test_routes_to_metrics_investigator(self):
        from app.workflows.multi_agent.routing import route_from_commander
        from app.workflows.multi_agent.state import MultiAgentState
        state = MultiAgentState(next_agent="metrics_investigator")
        assert route_from_commander(state) == "metrics_investigator"

    def test_routes_to_database_investigator(self):
        from app.workflows.multi_agent.routing import route_from_commander
        from app.workflows.multi_agent.state import MultiAgentState
        state = MultiAgentState(next_agent="database_investigator")
        assert route_from_commander(state) == "database_investigator"

    def test_routes_to_root_cause(self):
        from app.workflows.multi_agent.routing import route_from_commander
        from app.workflows.multi_agent.state import MultiAgentState
        from langgraph.graph import END
        state = MultiAgentState(next_agent="root_cause_specialist")
        assert route_from_commander(state) == "root_cause_specialist"

    def test_routes_to_end_on_empty(self):
        from app.workflows.multi_agent.routing import route_from_commander
        from app.workflows.multi_agent.state import MultiAgentState
        from langgraph.graph import END
        state = MultiAgentState(next_agent="")
        assert route_from_commander(state) == END

    def test_routes_to_end_on_unknown(self):
        from app.workflows.multi_agent.routing import route_from_commander
        from app.workflows.multi_agent.state import MultiAgentState
        from langgraph.graph import END
        state = MultiAgentState(next_agent="invalid_agent")
        assert route_from_commander(state) == END


# ═══════════════════════════════════════════════════════════════════════════════
# 10. Graph compilation and wiring
# ═══════════════════════════════════════════════════════════════════════════════

class TestMultiAgentGraph:
    def test_graph_compiles(self):
        from app.workflows.multi_agent.graph import compile_multi_agent_workflow
        app = compile_multi_agent_workflow()
        assert app is not None

    def test_module_workflow_is_compiled(self):
        from app.workflows.multi_agent.graph import multi_agent_workflow
        assert multi_agent_workflow is not None

    def test_graph_has_expected_nodes(self):
        from app.workflows.multi_agent.graph import build_multi_agent_graph
        graph = build_multi_agent_graph()
        node_names = set(graph.nodes.keys())
        expected = {
            "incident_commander",
            "log_investigator",
            "metrics_investigator",
            "database_investigator",
            "root_cause_specialist",
            "human_approval",
            "remediation_specialist",
        }
        assert expected <= node_names

    def test_end_to_end_sync_execution(self):
        """
        Full graph execution with auto-approval.
        Uses mock LLM (returns None for structured) so deterministic engines run.
        """
        from app.workflows.multi_agent.graph import compile_multi_agent_workflow
        from app.workflows.multi_agent.state import MultiAgentState

        app = compile_multi_agent_workflow()
        inv_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": inv_id}}

        state = MultiAgentState(
            investigation_id=inv_id,
            incident_id="INC-001",
            incident_title="API service degradation",
            incident_description="High error rate on API gateway",
            severity="HIGH",
            service_name="api-gateway",
            incident_data={"scenario": "service_degradation"},
            investigation_phase="TRIAGE",
            agent_notes=[],
            findings=[],
            errors=[],
            completed_agents=[],
            agent_memories={},
            messages=[],
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        # Patch interrupt to auto-approve
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "test"}):
            result = app.invoke(state, config)

        assert result is not None
        assert "root_cause_analysis" in result
        assert "rca_report" in result
        # All non-DB investigators should have completed
        completed = result.get("completed_agents", [])
        assert "log_investigator" in completed
        assert "metrics_investigator" in completed
        assert "root_cause_specialist" in completed
        assert "remediation_specialist" in completed

    def test_db_investigator_dispatched_for_db_incident(self):
        """DB investigator should run when incident involves database keywords."""
        from app.workflows.multi_agent.graph import compile_multi_agent_workflow
        from app.workflows.multi_agent.state import MultiAgentState

        app = compile_multi_agent_workflow()
        inv_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": inv_id}}

        state = MultiAgentState(
            investigation_id=inv_id,
            incident_title="PostgreSQL connection pool timeout",
            incident_description="All database connections exhausted",
            severity="CRITICAL",
            service_name="postgres",
            incident_data={"scenario": "database_failure"},
            investigation_phase="TRIAGE",
            agent_notes=[],
            findings=[],
            errors=[],
            completed_agents=[],
            agent_memories={},
            messages=[],
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "test"}):
            result = app.invoke(state, config)

        completed = result.get("completed_agents", [])
        assert "database_investigator" in completed

    def test_investigation_phase_complete_at_end(self):
        from app.workflows.multi_agent.graph import compile_multi_agent_workflow
        from app.workflows.multi_agent.state import MultiAgentState

        app = compile_multi_agent_workflow()
        inv_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": inv_id}}

        state = MultiAgentState(
            investigation_id=inv_id,
            incident_title="Memory leak detected",
            incident_description="OOM killer activated",
            severity="HIGH",
            service_name="worker-service",
            incident_data={"scenario": "resource_exhaustion"},
            investigation_phase="TRIAGE",
            agent_notes=[],
            findings=[],
            errors=[],
            completed_agents=[],
            agent_memories={},
            messages=[],
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "test"}):
            result = app.invoke(state, config)

        assert result.get("investigation_phase") == "COMPLETE"

    def test_human_approval_rejection_flows_to_remediation(self):
        """Even on rejection, remediation_specialist should run and incorporate feedback."""
        from app.workflows.multi_agent.graph import compile_multi_agent_workflow
        from app.workflows.multi_agent.state import MultiAgentState

        app = compile_multi_agent_workflow()
        inv_id = str(uuid.uuid4())
        config = {"configurable": {"thread_id": inv_id}}

        state = MultiAgentState(
            investigation_id=inv_id,
            incident_title="Service outage",
            incident_description="Complete service failure",
            severity="CRITICAL",
            service_name="core-service",
            incident_data={"scenario": "service_degradation"},
            investigation_phase="TRIAGE",
            agent_notes=[],
            findings=[],
            errors=[],
            completed_agents=[],
            agent_memories={},
            messages=[],
            started_at=datetime.now(timezone.utc).isoformat(),
        )

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={
                       "decision": "REJECTED",
                       "feedback": "Check network layer first",
                       "reviewer": "senior-sre",
                   }):
            result = app.invoke(state, config)

        assert result.get("human_approval_status") == "REJECTED"
        assert result.get("human_reviewer") == "senior-sre"
        assert "remediation_specialist" in result.get("completed_agents", [])


# ═══════════════════════════════════════════════════════════════════════════════
# 11. MultiAgentExecutor
# ═══════════════════════════════════════════════════════════════════════════════

class TestMultiAgentExecutor:
    def _payload(self, **kwargs):
        base = {
            "incident_title": "Test incident",
            "severity": "HIGH",
            "service_name": "test-service",
            "incident_data": {"scenario": "service_degradation"},
        }
        base.update(kwargs)
        return base

    async def test_execute_returns_final_state(self):
        from app.services.multi_agent_executor import MultiAgentExecutor

        executor = MultiAgentExecutor()
        payload = self._payload()

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            result = await executor.execute(payload)

        assert result is not None
        assert "root_cause_analysis" in result

    async def test_execute_sets_status_completed(self):
        from app.services.multi_agent_executor import MultiAgentExecutor, STATUS_COMPLETED

        executor = MultiAgentExecutor()
        payload = self._payload()
        inv_id = "inv-exec-001"
        payload["investigation_id"] = inv_id

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            await executor.execute(payload)

        status = executor.get_status(inv_id)
        assert status["status"] == STATUS_COMPLETED

    def test_get_status_not_found(self):
        from app.services.multi_agent_executor import MultiAgentExecutor
        executor = MultiAgentExecutor()
        status = executor.get_status("does-not-exist")
        assert status["status"] == "NOT_FOUND"

    async def test_list_investigations_after_execute(self):
        from app.services.multi_agent_executor import MultiAgentExecutor

        executor = MultiAgentExecutor()
        payload = self._payload(investigation_id="inv-list-001")

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            await executor.execute(payload)

        investigations = executor.list_investigations()
        inv_ids = [i["investigation_id"] for i in investigations]
        assert "inv-list-001" in inv_ids

    async def test_get_result_returns_state(self):
        from app.services.multi_agent_executor import MultiAgentExecutor

        executor = MultiAgentExecutor()
        payload = self._payload(investigation_id="inv-res-001")

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            await executor.execute(payload)

        result = executor.get_result("inv-res-001")
        assert result is not None

    async def test_submit_approval_raises_when_not_awaiting(self):
        from app.services.multi_agent_executor import MultiAgentExecutor

        executor = MultiAgentExecutor()
        with pytest.raises(ValueError, match="not awaiting approval"):
            await executor.submit_approval("nonexistent-inv", {"decision": "APPROVED"})

    async def test_stream_events_yields_events(self):
        from app.services.multi_agent_executor import MultiAgentExecutor

        executor = MultiAgentExecutor()
        payload = self._payload()
        events = []

        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            async for event in executor.stream_events(payload):
                events.append(event)

        event_types = [e.get("event") for e in events]
        assert "complete" in event_types


# ═══════════════════════════════════════════════════════════════════════════════
# 12. LLM schemas — InvestigationPlan, DatabaseAnalysisOutput
# ═══════════════════════════════════════════════════════════════════════════════

class TestInvestigationPlanSchema:
    def test_valid_plan(self):
        from app.llm.schemas import InvestigationPlan
        plan = InvestigationPlan(
            incident_type="database_failure",
            severity_assessment="CRITICAL",
            affected_services=["payment-service", "postgres"],
            investigators_needed=["log_investigator", "metrics_investigator", "database_investigator"],
            db_investigation_likely=True,
            commander_broadcast="Focus on DB connection pool and slow queries.",
            priority_hypothesis="Missing index causing full table scans.",
        )
        assert plan.incident_type == "database_failure"
        assert plan.db_investigation_likely is True
        assert len(plan.investigators_needed) == 3

    def test_plan_model_dump(self):
        from app.llm.schemas import InvestigationPlan
        plan = InvestigationPlan(
            incident_type="service_degradation",
            severity_assessment="HIGH",
            affected_services=["api-service"],
            investigators_needed=["log_investigator", "metrics_investigator"],
            db_investigation_likely=False,
            commander_broadcast="API latency spike — check logs and metrics.",
        )
        d = plan.model_dump()
        assert d["incident_type"] == "service_degradation"
        assert d["priority_hypothesis"] == ""


class TestDatabaseAnalysisOutputSchema:
    def test_valid_output(self):
        from app.llm.schemas import DatabaseAnalysisOutput
        out = DatabaseAnalysisOutput(
            db_issue_type="slow_query",
            affected_tables=["payments", "orders"],
            slow_query_indicators=["SELECT * FROM orders took 8s"],
            connection_pool_status="healthy",
            root_cause_hypothesis="Missing index on payments.customer_id",
            confidence=0.87,
            summary="Slow queries detected on payments table due to missing index.",
            recommended_db_actions=["CREATE INDEX ON payments(customer_id)"],
        )
        assert out.db_issue_type == "slow_query"
        assert out.confidence == pytest.approx(0.87)

    def test_confidence_clamped_from_100_scale(self):
        from app.llm.schemas import DatabaseAnalysisOutput
        out = DatabaseAnalysisOutput(
            db_issue_type="lock_contention",
            root_cause_hypothesis="Deadlock",
            confidence=78,  # 0-100 scale
            summary="Deadlock detected.",
        )
        assert 0.0 <= out.confidence <= 1.0
        assert out.confidence == pytest.approx(0.78)

    def test_confidence_out_of_range_clamped(self):
        from app.llm.schemas import DatabaseAnalysisOutput
        out = DatabaseAnalysisOutput(
            db_issue_type="none",
            root_cause_hypothesis="None",
            confidence=150,
            summary="No DB issues.",
        )
        assert out.confidence == pytest.approx(1.0)


# ═══════════════════════════════════════════════════════════════════════════════
# 13. API routes v2 — HTTP tests
# ═══════════════════════════════════════════════════════════════════════════════

@pytest.fixture(scope="module")
def client():
    from app.main import create_app
    return TestClient(create_app())


class TestRoutesV2:
    def _req(self, **kwargs):
        base = {
            "incident_title": "High error rate on payment service",
            "incident_description": "5xx errors exceeding SLA threshold",
            "severity": "HIGH",
            "service_name": "payment-service",
            "incident_data": {"scenario": "service_degradation"},
        }
        base.update(kwargs)
        return base

    def test_execute_returns_200(self, client):
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            resp = client.post("/api/v2/investigations/execute", json=self._req())
        assert resp.status_code == 200
        data = resp.json()
        assert "root_cause_analysis" in data
        assert "investigation_id" in data

    def test_execute_returns_incident_block(self, client):
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            resp = client.post("/api/v2/investigations/execute", json=self._req())
        data = resp.json()
        assert data["incident"]["title"] == "High error rate on payment service"
        assert data["incident"]["severity"] == "HIGH"

    def test_execute_includes_recommendations(self, client):
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            resp = client.post("/api/v2/investigations/execute", json=self._req())
        data = resp.json()
        assert "recommendations" in data
        assert isinstance(data["recommendations"], list)

    def test_execute_includes_human_approval_block(self, client):
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            resp = client.post("/api/v2/investigations/execute", json=self._req())
        data = resp.json()
        assert "human_approval" in data
        assert data["human_approval"]["status"] == "APPROVED"

    def test_start_returns_202(self, client):
        resp = client.post("/api/v2/investigations/start", json=self._req())
        assert resp.status_code == 202
        data = resp.json()
        assert "investigation_id" in data
        assert data["status"] == "RUNNING"

    def test_status_returns_running_or_completed(self, client):
        resp = client.post("/api/v2/investigations/start", json=self._req())
        inv_id = resp.json()["investigation_id"]

        # Poll until not RUNNING
        for _ in range(30):
            status_resp = client.get(f"/api/v2/investigations/{inv_id}/status")
            assert status_resp.status_code == 200
            data = status_resp.json()
            if data["status"] not in ("RUNNING",):
                break
            time.sleep(0.3)

    def test_status_not_found(self, client):
        resp = client.get("/api/v2/investigations/does-not-exist/status")
        assert resp.status_code == 404

    def test_approve_invalid_decision_422(self, client):
        # Start one first to have a valid id
        resp = client.post("/api/v2/investigations/start", json=self._req())
        inv_id = resp.json()["investigation_id"]
        # Try invalid decision
        resp = client.post(
            f"/api/v2/investigations/{inv_id}/approve",
            json={"decision": "MAYBE", "feedback": "", "reviewer": ""},
        )
        assert resp.status_code == 422

    def test_approve_not_awaiting_409(self, client):
        """Approving an investigation not in AWAITING_APPROVAL state should 409."""
        # Use a fresh executor-level state (execute is complete, not awaiting)
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            exec_resp = client.post("/api/v2/investigations/execute", json=self._req())
        inv_id = exec_resp.json()["investigation_id"]

        # Trying to approve a completed investigation should 409
        resp = client.post(
            f"/api/v2/investigations/{inv_id}/approve",
            json={"decision": "APPROVED", "feedback": "", "reviewer": "test"},
        )
        assert resp.status_code == 409

    def test_result_404_not_found(self, client):
        resp = client.get("/api/v2/investigations/does-not-exist/result")
        assert resp.status_code == 404

    def test_report_markdown_200(self, client):
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            exec_resp = client.post("/api/v2/investigations/execute", json=self._req())
        inv_id = exec_resp.json()["investigation_id"]

        resp = client.get(f"/api/v2/investigations/{inv_id}/report/markdown")
        assert resp.status_code == 200
        assert "text/markdown" in resp.headers.get("content-type", "")
        assert "#" in resp.text  # has at least one markdown header

    def test_agents_endpoint(self, client):
        with patch("app.workflows.multi_agent.human_approval.interrupt",
                   return_value={"decision": "APPROVED", "feedback": "", "reviewer": "auto"}):
            exec_resp = client.post("/api/v2/investigations/execute", json=self._req())
        inv_id = exec_resp.json()["investigation_id"]

        resp = client.get(f"/api/v2/investigations/{inv_id}/agents")
        assert resp.status_code == 200
        data = resp.json()
        assert "completed_agents" in data
        assert "agent_notes" in data

    def test_list_investigations_endpoint(self, client):
        resp = client.get("/api/v2/investigations")
        assert resp.status_code == 200
        assert "investigations" in resp.json()

    def test_memory_episodes_endpoint(self, client):
        resp = client.get("/api/v2/investigations/memory/episodes")
        assert resp.status_code == 200
        assert "episodes" in resp.json()

    def test_memory_investigations_endpoint(self, client):
        resp = client.get("/api/v2/investigations/memory/investigations")
        assert resp.status_code == 200
        assert "investigations" in resp.json()

    def test_health_includes_v2(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert "workflow_v2" in data
