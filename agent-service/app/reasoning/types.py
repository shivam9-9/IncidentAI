"""
Types for the Agent Reasoning Viewer.

Each agent emits structured ReasoningStep objects as it works, allowing
users to inspect the exact observations, hypotheses, LLM calls, and
conclusions that led to the final RCA.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class StepType(str, Enum):
    OBSERVATION  = "OBSERVATION"   # Agent reads/processes raw evidence
    HYPOTHESIS   = "HYPOTHESIS"    # Agent forms a testable hypothesis
    ANALYSIS     = "ANALYSIS"      # Deterministic engine result
    LLM_CALL     = "LLM_CALL"      # LLM invoked with prompt/response
    TOOL_USE     = "TOOL_USE"      # External tool (DB query, metric fetch, etc.)
    COMMUNICATION = "COMMUNICATION" # Agent-to-agent note sent/received
    CONCLUSION   = "CONCLUSION"    # Agent's final finding for this run
    ERROR        = "ERROR"         # An error or fallback occurred


class ReasoningStep(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    investigation_id: str
    agent_name: str
    step_index: int
    step_type: StepType
    title: str
    content: str
    confidence: float | None = None
    duration_ms: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    model_config = {"use_enum_values": True}


class AgentReasoningTrace(BaseModel):
    """Complete reasoning trace for one agent within one investigation."""
    investigation_id: str
    agent_name: str
    steps: list[ReasoningStep] = Field(default_factory=list)
    total_duration_ms: int | None = None
    final_confidence: float | None = None
    status: str = "in_progress"   # in_progress | completed | failed

    @property
    def step_count(self) -> int:
        return len(self.steps)

    def summary(self) -> dict[str, Any]:
        return {
            "investigation_id": self.investigation_id,
            "agent_name": self.agent_name,
            "step_count": self.step_count,
            "status": self.status,
            "final_confidence": self.final_confidence,
            "total_duration_ms": self.total_duration_ms,
            "step_types": [s.step_type for s in self.steps],
        }
