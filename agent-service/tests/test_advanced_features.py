"""
Tests for the advanced production-grade features:
  - Investigation Timeline (via agent reasoning steps)
  - Agent Reasoning Viewer (ReasoningTracker)
  - Confidence Scores API
  - Investigation Replay (SnapshotStore + ReplayService)
  - /api/v2 feature routes via TestClient
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.reasoning import reasoning_tracker, StepType
from app.reasoning.types import AgentReasoningTrace, ReasoningStep
from app.replay.store import InvestigationSnapshotStore, snapshot_store
from app.replay.service import ReplayService


# ── Shared client ─────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reset_singletons():
    """Clear shared state between tests."""
    reasoning_tracker._traces.clear()
    reasoning_tracker._inv_order.clear()
    snapshot_store.clear()
    yield


@pytest.fixture
def client():
    return TestClient(create_app())


# ═══════════════════════════════════════════════════════════════════════════════
# ReasoningTracker
# ═══════════════════════════════════════════════════════════════════════════════

class TestReasoningTracker:

    def test_observe_creates_step(self):
        step = reasoning_tracker.observe("inv-1", "log_investigator",
                                         "Reading logs", "Found 150 ERROR lines")
        assert step.step_type == StepType.OBSERVATION
        assert step.step_index == 0
        assert step.investigation_id == "inv-1"
        assert step.agent_name == "log_investigator"

    def test_multiple_steps_accumulate(self):
        reasoning_tracker.observe("inv-1", "log_investigator", "obs", "content")
        reasoning_tracker.hypothesize("inv-1", "log_investigator", "hyp", "DB overload", 0.7)
        reasoning_tracker.conclude("inv-1", "log_investigator", "root cause found", 0.85)

        trace = reasoning_tracker.get_trace("inv-1", "log_investigator")
        assert trace is not None
        assert trace.step_count == 3
        assert trace.steps[0].step_type == StepType.OBSERVATION
        assert trace.steps[1].step_type == StepType.HYPOTHESIS
        assert trace.steps[2].step_type == StepType.CONCLUSION
        assert trace.steps[2].confidence == 0.85

    def test_llm_call_step(self):
        step = reasoning_tracker.llm_call(
            "inv-2", "root_cause_specialist",
            "LLM root cause enrichment",
            "Prompt: analyze findings",
            "Response: DB connection pool exhausted",
            duration_ms=1200,
        )
        assert step.step_type == StepType.LLM_CALL
        assert step.duration_ms == 1200
        assert "PROMPT:" in step.content
        assert "RESPONSE:" in step.content

    def test_communication_step(self):
        step = reasoning_tracker.communicate(
            "inv-3", "log_investigator",
            "root_cause_specialist", "ALERT", "DB errors detected")
        assert step.step_type == StepType.COMMUNICATION
        assert step.metadata["to_agent"] == "root_cause_specialist"

    def test_complete_marks_trace(self):
        reasoning_tracker.observe("inv-4", "metrics_investigator", "obs", "data")
        reasoning_tracker.complete("inv-4", "metrics_investigator",
                                   final_confidence=0.78, total_duration_ms=3200)
        trace = reasoning_tracker.get_trace("inv-4", "metrics_investigator")
        assert trace.status == "completed"
        assert trace.final_confidence == 0.78
        assert trace.total_duration_ms == 3200

    def test_fail_marks_trace(self):
        reasoning_tracker.observe("inv-5", "incident_commander", "obs", "data")
        reasoning_tracker.fail("inv-5", "incident_commander")
        trace = reasoning_tracker.get_trace("inv-5", "incident_commander")
        assert trace.status == "failed"

    def test_get_all_traces(self):
        for agent in ["log_investigator", "metrics_investigator", "root_cause_specialist"]:
            reasoning_tracker.observe("inv-6", agent, "obs", "data")
        traces = reasoning_tracker.get_all_traces("inv-6")
        assert len(traces) == 3
        assert "log_investigator" in traces

    def test_investigation_summary(self):
        reasoning_tracker.observe("inv-7", "agent_a", "obs", "data")
        reasoning_tracker.complete("inv-7", "agent_a", 0.9)
        reasoning_tracker.observe("inv-7", "agent_b", "obs", "data")
        reasoning_tracker.complete("inv-7", "agent_b", 0.75)

        summary = reasoning_tracker.get_investigation_summary("inv-7")
        assert len(summary) == 2
        names = {s["agent_name"] for s in summary}
        assert names == {"agent_a", "agent_b"}

    def test_list_investigations(self):
        reasoning_tracker.observe("inv-10", "agent_x", "obs", "data")
        reasoning_tracker.observe("inv-11", "agent_y", "obs", "data")
        inv_list = reasoning_tracker.list_investigations()
        assert "inv-10" in inv_list
        assert "inv-11" in inv_list

    def test_clear_removes_investigation(self):
        reasoning_tracker.observe("inv-clear", "agent", "obs", "data")
        reasoning_tracker.clear("inv-clear")
        assert reasoning_tracker.get_trace("inv-clear", "agent") is None

    def test_lru_eviction(self):
        tracker = reasoning_tracker.__class__()
        tracker.MAX_INVESTIGATIONS = 3
        for i in range(4):
            tracker.observe(f"inv-{i}", "agent", "obs", "data")
        assert tracker.get_trace("inv-0", "agent") is None  # evicted
        assert tracker.get_trace("inv-3", "agent") is not None

    def test_error_step(self):
        step = reasoning_tracker.error("inv-err", "db_investigator",
                                        "Connection timeout", {"host": "db-primary"})
        assert step.step_type == StepType.ERROR
        assert step.metadata["host"] == "db-primary"

    def test_step_index_increments(self):
        for i in range(5):
            step = reasoning_tracker.observe("inv-idx", "agent", f"obs {i}", "data")
            assert step.step_index == i


# ═══════════════════════════════════════════════════════════════════════════════
# InvestigationSnapshotStore
# ═══════════════════════════════════════════════════════════════════════════════

class TestSnapshotStore:

    def _sample_state(self, title="DB Outage") -> dict:
        return {
            "incident_title": title,
            "severity": "CRITICAL",
            "service_name": "payments-api",
            "raw_logs": [{"message": "ERROR connection timeout"}],
            "raw_metrics": [{"name": "cpu", "value": 98.5}],
            "log_analysis": {"confidence": 0.82, "anomaly_count": 5},
            "metrics_analysis": {"confidence": 0.74, "spike_count": 2},
            "root_cause_analysis": {"primary_cause": "DB pool exhausted", "confidence": 0.88},
            "recommendations": ["Increase pool size", "Add read replica"],
            "rca_report": {"executive_summary": "Database connection pool exhausted"},
            "completed_agents": ["incident_commander", "log_investigator"],
        }

    def test_save_and_retrieve(self):
        state = self._sample_state()
        snap = snapshot_store.save("inv-snap-1", state)

        assert snap.investigation_id == "inv-snap-1"
        assert snap.incident_title == "DB Outage"
        assert snap.severity == "CRITICAL"
        assert snap.snapshot_id  # UUID assigned

        retrieved = snapshot_store.get("inv-snap-1")
        assert retrieved is not None
        assert retrieved.snapshot_id == snap.snapshot_id

    def test_confidence_scores_extracted(self):
        state = self._sample_state()
        snap = snapshot_store.save("inv-scores", state)
        assert snap.confidence_scores.get("log_analysis") == pytest.approx(0.82)
        assert snap.confidence_scores.get("metrics_analysis") == pytest.approx(0.74)

    def test_list_all(self):
        snapshot_store.save("inv-list-a", self._sample_state("Incident A"))
        snapshot_store.save("inv-list-b", self._sample_state("Incident B"))
        listing = snapshot_store.list_all()
        ids = {s["investigation_id"] for s in listing}
        assert "inv-list-a" in ids
        assert "inv-list-b" in ids

    def test_list_by_tenant(self):
        snapshot_store.save("inv-t1", self._sample_state(), tenant_id="tenant-A")
        snapshot_store.save("inv-t2", self._sample_state(), tenant_id="tenant-B")
        listing_a = snapshot_store.list_all(tenant_id="tenant-A")
        assert all(s["tenant_id"] == "tenant-A" for s in listing_a)

    def test_delete(self):
        snapshot_store.save("inv-del", self._sample_state())
        assert snapshot_store.delete("inv-del")
        assert snapshot_store.get("inv-del") is None

    def test_delete_nonexistent(self):
        assert not snapshot_store.delete("nonexistent-id")

    def test_to_replay_input(self):
        state = self._sample_state()
        snap = snapshot_store.save("inv-replay-input", state)
        replay_input = snap.to_replay_input()

        assert replay_input["investigation_id"].startswith("replay-inv-replay-input-")
        assert replay_input["incident_title"] == "DB Outage"
        assert replay_input["severity"] == "CRITICAL"
        assert replay_input["_replay_of"] == "inv-replay-input"
        assert replay_input["_snapshot_id"] == snap.snapshot_id

    def test_export_json(self):
        snapshot_store.save("inv-json", self._sample_state())
        json_str = snapshot_store.export_json("inv-json")
        assert json_str is not None
        import json
        data = json.loads(json_str)
        assert data["investigation_id"] == "inv-json"

    def test_export_json_nonexistent(self):
        assert snapshot_store.export_json("does-not-exist") is None

    def test_lru_eviction(self):
        store = InvestigationSnapshotStore()
        store.MAX_SNAPSHOTS = 3
        for i in range(4):
            store.save(f"inv-{i}", self._sample_state(f"Incident {i}"))
        assert store.get("inv-0") is None  # evicted
        assert store.get("inv-3") is not None

    def test_snapshot_immutable(self):
        snap = snapshot_store.save("inv-immut", self._sample_state())
        with pytest.raises(Exception):
            snap.incident_title = "Modified"  # frozen model

    def test_summary_dict(self):
        snap = snapshot_store.save("inv-sum", self._sample_state())
        listing = snapshot_store.list_all()
        match = next(s for s in listing if s["investigation_id"] == "inv-sum")
        assert match["has_rca_report"] is True
        assert "CRITICAL" == match["severity"]


# ═══════════════════════════════════════════════════════════════════════════════
# ReplayService
# ═══════════════════════════════════════════════════════════════════════════════

class TestReplayService:

    def _save_snapshot(self, inv_id: str) -> None:
        state = {
            "incident_title": "High CPU",
            "severity": "HIGH",
            "service_name": "api-gateway",
            "raw_logs": [{"message": "CPU spike"}],
            "raw_metrics": [{"name": "cpu", "value": 99.0}],
            "root_cause_analysis": {"primary_cause": "CPU runaway", "confidence": 0.80},
            "recommendations": ["Scale out", "Profile CPU"],
            "rca_report": {"executive_summary": "CPU runaway"},
            "completed_agents": ["log_investigator", "metrics_investigator"],
        }
        snapshot_store.save(inv_id, state)

    def test_require_missing_raises_value_error(self):
        svc = ReplayService()
        with pytest.raises(ValueError, match="No snapshot found"):
            svc._require("nonexistent")

    def test_require_existing(self):
        self._save_snapshot("inv-req")
        svc = ReplayService()
        snap = svc._require("inv-req")
        assert snap.investigation_id == "inv-req"

    def test_diff(self):
        state_a = {
            "incident_title": "X",
            "severity": "HIGH",
            "service_name": "svc",
            "root_cause_analysis": {"primary_cause": "DB overload", "confidence": 0.75},
            "completed_agents": ["agent_a"],
        }
        state_b = {
            "incident_title": "X",
            "severity": "HIGH",
            "service_name": "svc",
            "root_cause_analysis": {"primary_cause": "DB overload", "confidence": 0.90},
            "completed_agents": ["agent_a", "agent_b"],
        }
        snapshot_store.save("inv-diff-a", state_a)
        snapshot_store.save("inv-diff-b", state_b)

        svc = ReplayService()
        diff = svc.diff("inv-diff-a", "inv-diff-b")

        assert diff["root_cause_match"] is True
        assert diff["confidence_delta"] == pytest.approx(0.15, abs=0.01)
        assert "agent_b" in diff["agents_b"]

    def test_diff_mismatch(self):
        state_a = {
            "incident_title": "X", "severity": "HIGH", "service_name": "svc",
            "root_cause_analysis": {"primary_cause": "memory leak", "confidence": 0.6},
            "completed_agents": [],
        }
        state_b = {
            "incident_title": "X", "severity": "HIGH", "service_name": "svc",
            "root_cause_analysis": {"primary_cause": "CPU spike", "confidence": 0.85},
            "completed_agents": [],
        }
        snapshot_store.save("inv-mismatch-a", state_a)
        snapshot_store.save("inv-mismatch-b", state_b)

        svc = ReplayService()
        diff = svc.diff("inv-mismatch-a", "inv-mismatch-b")
        assert diff["root_cause_match"] is False


# ═══════════════════════════════════════════════════════════════════════════════
# HTTP API — /api/v2/reasoning, /api/v2/confidence, /api/v2/snapshots, /api/v2/replay
# ═══════════════════════════════════════════════════════════════════════════════

class TestFeatureRoutes:

    # ── Reasoning endpoints ───────────────────────────────────────────────────

    def test_get_reasoning_404(self, client):
        r = client.get("/api/v2/reasoning/unknown-inv")
        assert r.status_code == 404

    def test_get_reasoning_returns_traces(self, client):
        reasoning_tracker.observe("http-inv-1", "agent_a", "obs", "data")
        reasoning_tracker.observe("http-inv-1", "agent_b", "obs", "data")
        r = client.get("/api/v2/reasoning/http-inv-1")
        assert r.status_code == 200
        body = r.json()
        assert body["agent_count"] == 2
        assert "agent_a" in body["agents"]

    def test_get_agent_reasoning_404(self, client):
        r = client.get("/api/v2/reasoning/inv-x/agents/nonexistent")
        assert r.status_code == 404

    def test_get_agent_reasoning_ok(self, client):
        reasoning_tracker.observe("http-inv-2", "my_agent", "step 1", "content")
        reasoning_tracker.conclude("http-inv-2", "my_agent", "done", 0.9)
        r = client.get("/api/v2/reasoning/http-inv-2/agents/my_agent")
        assert r.status_code == 200
        body = r.json()
        assert body["agent_name"] == "my_agent"
        assert len(body["steps"]) == 2

    def test_get_reasoning_summary(self, client):
        reasoning_tracker.observe("sum-inv", "ag1", "obs", "d")
        reasoning_tracker.complete("sum-inv", "ag1", 0.8)
        r = client.get("/api/v2/reasoning/sum-inv/summary")
        assert r.status_code == 200
        body = r.json()
        assert body["total_agents"] == 1

    def test_list_reasoning_investigations(self, client):
        reasoning_tracker.observe("li-inv-1", "ag", "obs", "d")
        reasoning_tracker.observe("li-inv-2", "ag", "obs", "d")
        r = client.get("/api/v2/reasoning")
        assert r.status_code == 200
        invs = r.json()["investigations"]
        assert "li-inv-1" in invs
        assert "li-inv-2" in invs

    # ── Confidence endpoints ──────────────────────────────────────────────────

    def test_confidence_404(self, client):
        r = client.get("/api/v2/confidence/unknown-inv")
        assert r.status_code == 404

    def test_confidence_from_snapshot(self, client):
        state = {
            "incident_title": "T", "severity": "HIGH", "service_name": "svc",
            "log_analysis": {"confidence": 0.75},
            "root_cause_analysis": {"primary_cause": "X", "confidence": 0.88},
            "completed_agents": [],
        }
        snapshot_store.save("conf-inv-1", state)
        r = client.get("/api/v2/confidence/conf-inv-1")
        assert r.status_code == 200
        body = r.json()
        assert "overall_confidence" in body
        assert "interpretation" in body

    def test_confidence_from_traces(self, client):
        reasoning_tracker.observe("conf-inv-2", "agent", "obs", "d")
        reasoning_tracker.complete("conf-inv-2", "agent", final_confidence=0.72)
        r = client.get("/api/v2/confidence/conf-inv-2")
        assert r.status_code == 200
        body = r.json()
        assert body["agent_scores"]["agent"] == pytest.approx(0.72)

    def test_confidence_interpretation(self, client):
        state = {
            "incident_title": "T", "severity": "HIGH", "service_name": "svc",
            "root_cause_analysis": {"primary_cause": "X", "confidence": 0.9},
            "completed_agents": [],
        }
        snapshot_store.save("conf-inv-3", state)
        r = client.get("/api/v2/confidence/conf-inv-3")
        body = r.json()
        assert "high" in body["interpretation"]

    # ── Snapshot endpoints ────────────────────────────────────────────────────

    def test_list_snapshots_empty(self, client):
        r = client.get("/api/v2/snapshots")
        assert r.status_code == 200
        assert r.json()["count"] == 0

    def test_list_snapshots_with_data(self, client):
        state = {
            "incident_title": "X", "severity": "HIGH", "service_name": "svc",
            "completed_agents": [],
        }
        snapshot_store.save("snap-list-1", state)
        r = client.get("/api/v2/snapshots")
        assert r.status_code == 200
        assert r.json()["count"] == 1

    def test_get_snapshot_ok(self, client):
        state = {
            "incident_title": "DB crash", "severity": "CRITICAL", "service_name": "db",
            "completed_agents": ["log_investigator"],
        }
        snapshot_store.save("snap-get-1", state)
        r = client.get("/api/v2/snapshots/snap-get-1")
        assert r.status_code == 200
        body = r.json()
        assert body["investigation_id"] == "snap-get-1"
        assert body["incident_title"] == "DB crash"

    def test_get_snapshot_404(self, client):
        r = client.get("/api/v2/snapshots/does-not-exist")
        assert r.status_code == 404

    def test_delete_snapshot_ok(self, client):
        state = {"incident_title": "X", "severity": "LOW", "service_name": "s", "completed_agents": []}
        snapshot_store.save("snap-del-1", state)
        r = client.delete("/api/v2/snapshots/snap-del-1")
        assert r.status_code == 200
        assert snapshot_store.get("snap-del-1") is None

    def test_delete_snapshot_404(self, client):
        r = client.delete("/api/v2/snapshots/nonexistent")
        assert r.status_code == 404

    # ── Replay endpoints ──────────────────────────────────────────────────────

    def test_replay_404_no_snapshot(self, client):
        r = client.post("/api/v2/replay", json={"investigation_id": "ghost-inv", "mode": "sync"})
        assert r.status_code == 404

    def test_replay_diff_missing(self, client):
        r = client.get("/api/v2/replay/diff?investigation_a=x&investigation_b=y")
        assert r.status_code == 404

    def test_replay_diff_ok(self, client):
        state = lambda c: {
            "incident_title": "X", "severity": "HIGH", "service_name": "s",
            "root_cause_analysis": {"primary_cause": "DB overload", "confidence": c},
            "completed_agents": [],
        }
        snapshot_store.save("diff-a", state(0.75))
        snapshot_store.save("diff-b", state(0.90))
        r = client.get("/api/v2/replay/diff?investigation_a=diff-a&investigation_b=diff-b")
        assert r.status_code == 200
        body = r.json()
        assert body["root_cause_match"] is True
        assert body["confidence_delta"] == pytest.approx(0.15, abs=0.01)

    # ── Audit log endpoint ────────────────────────────────────────────────────

    def test_audit_log_empty(self, client):
        r = client.get("/api/v2/audit")
        assert r.status_code == 200
        assert r.json()["count"] == 0
