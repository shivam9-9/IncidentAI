"""
AgentReasoningTracker — collects and stores reasoning steps per investigation.

Each BaseSpecialist calls self._tracker.step(...) to emit a step.
Traces are kept in-memory and optionally persisted via the DB callback.
"""
from __future__ import annotations

import time
from collections import defaultdict
from typing import Any

from .types import AgentReasoningTrace, ReasoningStep, StepType


class AgentReasoningTracker:
    """
    Thread-safe (GIL-safe for CPython) in-memory store of agent reasoning.

    Keyed by (investigation_id, agent_name).  Traces are evicted when
    :meth:`clear` is called or when the store exceeds MAX_INVESTIGATIONS.
    """

    MAX_INVESTIGATIONS = 500

    def __init__(self) -> None:
        # { investigation_id -> { agent_name -> AgentReasoningTrace } }
        self._traces: dict[str, dict[str, AgentReasoningTrace]] = defaultdict(dict)
        self._inv_order: list[str] = []   # LRU eviction list

    # ── Record steps ──────────────────────────────────────────────────────────

    def step(
        self,
        investigation_id: str,
        agent_name: str,
        step_type: StepType,
        title: str,
        content: str,
        confidence: float | None = None,
        duration_ms: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ReasoningStep:
        trace = self._get_or_create(investigation_id, agent_name)
        step = ReasoningStep(
            investigation_id=investigation_id,
            agent_name=agent_name,
            step_index=len(trace.steps),
            step_type=step_type,
            title=title,
            content=content,
            confidence=confidence,
            duration_ms=duration_ms,
            metadata=metadata or {},
        )
        trace.steps.append(step)
        return step

    # ── Convenience wrappers ──────────────────────────────────────────────────

    def observe(self, inv_id: str, agent: str, title: str, content: str,
                metadata: dict | None = None) -> ReasoningStep:
        return self.step(inv_id, agent, StepType.OBSERVATION, title, content, metadata=metadata)

    def hypothesize(self, inv_id: str, agent: str, title: str, hypothesis: str,
                    confidence: float | None = None) -> ReasoningStep:
        return self.step(inv_id, agent, StepType.HYPOTHESIS, title, hypothesis, confidence=confidence)

    def analyze(self, inv_id: str, agent: str, title: str, result: str,
                confidence: float | None = None, duration_ms: int | None = None,
                metadata: dict | None = None) -> ReasoningStep:
        return self.step(inv_id, agent, StepType.ANALYSIS, title, result,
                         confidence=confidence, duration_ms=duration_ms, metadata=metadata)

    def llm_call(self, inv_id: str, agent: str, title: str,
                 prompt_summary: str, response_summary: str,
                 duration_ms: int | None = None, metadata: dict | None = None) -> ReasoningStep:
        content = f"PROMPT: {prompt_summary}\n\nRESPONSE: {response_summary}"
        return self.step(inv_id, agent, StepType.LLM_CALL, title, content,
                         duration_ms=duration_ms, metadata=metadata)

    def communicate(self, inv_id: str, agent: str, to_agent: str, note_type: str,
                    content: str) -> ReasoningStep:
        return self.step(inv_id, agent, StepType.COMMUNICATION,
                         f"Note → {to_agent} [{note_type}]", content,
                         metadata={"to_agent": to_agent, "note_type": note_type})

    def conclude(self, inv_id: str, agent: str, conclusion: str,
                 confidence: float | None = None, duration_ms: int | None = None) -> ReasoningStep:
        return self.step(inv_id, agent, StepType.CONCLUSION,
                         "Agent conclusion", conclusion,
                         confidence=confidence, duration_ms=duration_ms)

    def error(self, inv_id: str, agent: str, error_msg: str,
              metadata: dict | None = None) -> ReasoningStep:
        return self.step(inv_id, agent, StepType.ERROR, "Error", error_msg, metadata=metadata)

    # ── Mark completion ───────────────────────────────────────────────────────

    def complete(self, inv_id: str, agent: str,
                 final_confidence: float | None = None,
                 total_duration_ms: int | None = None) -> None:
        trace = self._traces.get(inv_id, {}).get(agent)
        if trace:
            trace.status = "completed"
            trace.final_confidence = final_confidence
            trace.total_duration_ms = total_duration_ms

    def fail(self, inv_id: str, agent: str) -> None:
        trace = self._traces.get(inv_id, {}).get(agent)
        if trace:
            trace.status = "failed"

    # ── Query ─────────────────────────────────────────────────────────────────

    def get_trace(self, inv_id: str, agent: str) -> AgentReasoningTrace | None:
        return self._traces.get(inv_id, {}).get(agent)

    def get_all_traces(self, inv_id: str) -> dict[str, AgentReasoningTrace]:
        return dict(self._traces.get(inv_id, {}))

    def get_investigation_summary(self, inv_id: str) -> list[dict[str, Any]]:
        return [trace.summary() for trace in self._traces.get(inv_id, {}).values()]

    def list_investigations(self) -> list[str]:
        return list(self._traces.keys())

    # ── Housekeeping ──────────────────────────────────────────────────────────

    def clear(self, inv_id: str) -> None:
        self._traces.pop(inv_id, None)
        if inv_id in self._inv_order:
            self._inv_order.remove(inv_id)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _get_or_create(self, investigation_id: str, agent_name: str) -> AgentReasoningTrace:
        if investigation_id not in self._traces:
            if len(self._inv_order) >= self.MAX_INVESTIGATIONS:
                oldest = self._inv_order.pop(0)
                self._traces.pop(oldest, None)
            self._inv_order.append(investigation_id)

        if agent_name not in self._traces[investigation_id]:
            self._traces[investigation_id][agent_name] = AgentReasoningTrace(
                investigation_id=investigation_id,
                agent_name=agent_name,
            )
        return self._traces[investigation_id][agent_name]


# Module-level singleton — imported by BaseSpecialist and API routes
reasoning_tracker = AgentReasoningTracker()
