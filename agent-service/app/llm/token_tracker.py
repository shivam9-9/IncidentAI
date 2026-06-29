"""
Token Usage Tracker
───────────────────
Thread-safe, in-process aggregator for LLM token consumption.

Records are kept in memory (suitable for a single-process deployment); swap
to Redis or a database for multi-process environments.

Usage
-----
The global ``token_tracker`` singleton is consumed by ``LangChainLLMClient``
and exposed via the ``GET /llm/usage`` API endpoint.

    tracker = token_tracker
    tracker.record(agent_name="log_analyzer", model="gpt-4o-mini",
                   prompt_tokens=512, completion_tokens=128, structured=True)
    stats = tracker.get_stats()
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


# ── data models ───────────────────────────────────────────────────────────────

@dataclass
class TokenUsageRecord:
    agent_name:        str
    model:             str
    prompt_tokens:     int
    completion_tokens: int
    total_tokens:      int
    structured:        bool    = False  # True if it was a generate_structured() call
    call_type:         str     = "text" # "text" | "structured"
    timestamp:         str     = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_ms:       int     = 0
    success:           bool    = True
    error:             str     = ""


@dataclass
class AgentTokenStats:
    agent_name:        str
    total_calls:       int = 0
    successful_calls:  int = 0
    failed_calls:      int = 0
    prompt_tokens:     int = 0
    completion_tokens: int = 0
    total_tokens:      int = 0
    structured_calls:  int = 0


# ── tracker ───────────────────────────────────────────────────────────────────

class TokenTracker:
    """
    Thread-safe token usage aggregator.

    Public methods
    --------------
    record(agent_name, model, prompt_tokens, completion_tokens, ...)
        Add a usage record (called by LangChainLLMClient after every LLM call).

    record_error(agent_name, model, error, ...)
        Add a failed-call record.

    get_stats() → dict
        Return full statistics: totals, per-model breakdown, per-agent breakdown,
        and the raw record list (capped at 500 most recent).

    get_total_tokens() → int
        Convenience: cumulative token count across all calls.

    reset()
        Clear all records (useful for testing).
    """

    def __init__(self, max_records: int = 1_000) -> None:
        self._lock       = threading.Lock()
        self._records:   list[TokenUsageRecord] = []
        self._max_records = max_records

        # Aggregate counters (updated atomically with _lock)
        self._prompt_tokens:     int = 0
        self._completion_tokens: int = 0
        self._total_tokens:      int = 0
        self._total_calls:       int = 0
        self._failed_calls:      int = 0

        # Per-agent breakdown
        self._by_agent: dict[str, AgentTokenStats] = {}

        # Per-model breakdown
        self._by_model: dict[str, dict[str, int]] = {}

    # ── write ─────────────────────────────────────────────────────────────────

    def record(
        self,
        agent_name:        str,
        model:             str,
        prompt_tokens:     int,
        completion_tokens: int,
        structured:        bool = False,
        duration_ms:       int  = 0,
    ) -> None:
        total = prompt_tokens + completion_tokens
        rec   = TokenUsageRecord(
            agent_name        = agent_name,
            model             = model,
            prompt_tokens     = prompt_tokens,
            completion_tokens = completion_tokens,
            total_tokens      = total,
            structured        = structured,
            call_type         = "structured" if structured else "text",
            duration_ms       = duration_ms,
            success           = True,
        )
        with self._lock:
            self._append(rec)
            self._prompt_tokens     += prompt_tokens
            self._completion_tokens += completion_tokens
            self._total_tokens      += total
            self._total_calls       += 1
            self._update_agent(agent_name, rec)
            self._update_model(model, prompt_tokens, completion_tokens)

    def record_error(
        self,
        agent_name: str,
        model:      str,
        error:      str,
        duration_ms: int = 0,
    ) -> None:
        rec = TokenUsageRecord(
            agent_name        = agent_name,
            model             = model,
            prompt_tokens     = 0,
            completion_tokens = 0,
            total_tokens      = 0,
            duration_ms       = duration_ms,
            success           = False,
            error             = error[:200],
        )
        with self._lock:
            self._append(rec)
            self._total_calls  += 1
            self._failed_calls += 1
            self._update_agent(agent_name, rec)

    # ── read ──────────────────────────────────────────────────────────────────

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            by_agent = {
                name: {
                    "agent_name":       stats.agent_name,
                    "total_calls":      stats.total_calls,
                    "successful_calls": stats.successful_calls,
                    "failed_calls":     stats.failed_calls,
                    "prompt_tokens":    stats.prompt_tokens,
                    "completion_tokens": stats.completion_tokens,
                    "total_tokens":     stats.total_tokens,
                    "structured_calls": stats.structured_calls,
                }
                for name, stats in self._by_agent.items()
            }
            # Most-recent 100 records returned to client
            recent = [
                {
                    "agent_name":        r.agent_name,
                    "model":             r.model,
                    "prompt_tokens":     r.prompt_tokens,
                    "completion_tokens": r.completion_tokens,
                    "total_tokens":      r.total_tokens,
                    "call_type":         r.call_type,
                    "success":           r.success,
                    "error":             r.error,
                    "duration_ms":       r.duration_ms,
                    "timestamp":         r.timestamp,
                }
                for r in self._records[-100:]
            ]
            return {
                "totals": {
                    "prompt_tokens":     self._prompt_tokens,
                    "completion_tokens": self._completion_tokens,
                    "total_tokens":      self._total_tokens,
                    "total_calls":       self._total_calls,
                    "failed_calls":      self._failed_calls,
                    "success_rate":      round(
                        (self._total_calls - self._failed_calls) / max(self._total_calls, 1), 3
                    ),
                },
                "by_model": dict(self._by_model),
                "by_agent": by_agent,
                "recent_calls": recent,
            }

    def get_total_tokens(self) -> int:
        with self._lock:
            return self._total_tokens

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
            self._prompt_tokens     = 0
            self._completion_tokens = 0
            self._total_tokens      = 0
            self._total_calls       = 0
            self._failed_calls      = 0
            self._by_agent.clear()
            self._by_model.clear()

    # ── internals ─────────────────────────────────────────────────────────────

    def _append(self, rec: TokenUsageRecord) -> None:
        self._records.append(rec)
        if len(self._records) > self._max_records:
            # Trim oldest 10 %
            trim = self._max_records // 10
            self._records = self._records[trim:]

    def _update_agent(self, name: str, rec: TokenUsageRecord) -> None:
        if name not in self._by_agent:
            self._by_agent[name] = AgentTokenStats(agent_name=name)
        stats = self._by_agent[name]
        stats.total_calls += 1
        if rec.success:
            stats.successful_calls += 1
        else:
            stats.failed_calls += 1
        stats.prompt_tokens     += rec.prompt_tokens
        stats.completion_tokens += rec.completion_tokens
        stats.total_tokens      += rec.total_tokens
        if rec.structured:
            stats.structured_calls += 1

    def _update_model(self, model: str, prompt: int, completion: int) -> None:
        if model not in self._by_model:
            self._by_model[model] = {
                "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0,
            }
        m = self._by_model[model]
        m["prompt_tokens"]     += prompt
        m["completion_tokens"] += completion
        m["total_tokens"]      += prompt + completion
        m["calls"]             += 1


# ── global singleton ──────────────────────────────────────────────────────────

token_tracker = TokenTracker()
