"""
Database Investigator specialist — only dispatched when DB involvement is likely.

Responsibilities
────────────────
* Reads log_analysis for DB-related findings (database_error, timeout_pattern).
* Reads metrics_analysis for resource pressure correlated with DB slowdown.
* Reads ALERT notes from log_investigator and metrics_investigator.
* Applies DB-specific pattern scoring (slow query, lock contention, pool exhaustion).
* Uses LLM to produce a DatabaseAnalysisOutput with DB root cause hypothesis.
* Posts a detailed FINDING note to root_cause_specialist.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

from app.agents.specialists.base_specialist import BaseSpecialist
from app.llm.schemas import DatabaseAnalysisOutput
from app.workflows.multi_agent.state import AgentNote, MultiAgentState

logger = logging.getLogger(__name__)

# ── pattern scoring ────────────────────────────────────────────────────────
_SLOW_QUERY_PATTERNS = [
    re.compile(r"slow.?quer", re.I),
    re.compile(r"query.+\d+ms", re.I),
    re.compile(r"query.+timeout", re.I),
    re.compile(r"execution.+time.+exceed", re.I),
]
_POOL_PATTERNS = [
    re.compile(r"connection.?pool", re.I),
    re.compile(r"no.available.connection", re.I),
    re.compile(r"pool.exhausted", re.I),
    re.compile(r"HikariPool", re.I),
    re.compile(r"max.connections.reached", re.I),
]
_LOCK_PATTERNS = [
    re.compile(r"deadlock", re.I),
    re.compile(r"lock.wait", re.I),
    re.compile(r"lock.contention", re.I),
    re.compile(r"transaction.rollback", re.I),
]
_REPLICATION_PATTERNS = [
    re.compile(r"replication.lag", re.I),
    re.compile(r"replica.behind", re.I),
    re.compile(r"slave.lag", re.I),
]


def _score_text(text: str, patterns: list[re.Pattern]) -> int:
    return sum(1 for p in patterns if p.search(text))


def _extract_db_findings_from_log(log_analysis: dict) -> list[dict]:
    """Extract database-related findings from log_analysis."""
    findings = log_analysis.get("findings") or []
    # LogFinding.type values for DB-related findings
    db_types = {"database_error", "timeout"}
    result = []
    for f in findings:
        if isinstance(f, dict):
            ftype = f.get("type") or f.get("finding_type") or ""
            if ftype in db_types:
                result.append(f)
        else:
            ftype = getattr(f, "type", getattr(f, "finding_type", ""))
            if ftype in db_types:
                result.append(f.model_dump() if hasattr(f, "model_dump") else f.__dict__)
    return result


def _build_db_prompt(
    state: MultiAgentState,
    db_log_findings: list[dict],
    metric_summary: str,
    notes_text: str,
    pattern_scores: dict[str, int],
) -> str:
    log_text = "\n".join(
        f"- [{f.get('finding_type', '?')}] {f.get('pattern', f.get('description', ''))}"
        for f in db_log_findings
    ) or "No DB-specific log findings."

    return f"""You are a Database Investigator analysing database health for a production incident.

Incident: {state.get("incident_title", "Unknown")}
Severity: {state.get("severity", "UNKNOWN")}
Service:  {state.get("service_name", "Unknown")}

Notes from other investigators:
{notes_text}

DB-related log findings:
{log_text}

Metrics context:
{metric_summary}

Pattern detection scores (0 = not detected):
- Slow query patterns: {pattern_scores.get("slow_query", 0)}
- Connection pool patterns: {pattern_scores.get("pool", 0)}
- Lock contention patterns: {pattern_scores.get("lock", 0)}
- Replication lag patterns: {pattern_scores.get("replication", 0)}

Based on this evidence, identify the primary database issue and provide a
detailed hypothesis about the root cause and recommended immediate actions.
"""


class DatabaseInvestigatorAgent(BaseSpecialist):
    name = "database_investigator"

    def _execute(
        self,
        state: MultiAgentState,
        memory: dict[str, Any],
        notes: list[AgentNote],
    ) -> dict:
        log_analysis      = state.get("log_analysis") or {}
        metrics_analysis  = state.get("metrics_analysis") or {}
        incident_data     = state.get("incident_data") or {}

        # ── extract DB-relevant evidence ───────────────────────────────────
        db_log_findings = _extract_db_findings_from_log(log_analysis)

        # Build text corpus for pattern matching
        corpus_parts = []
        for f in db_log_findings:
            corpus_parts.append(str(f.get("pattern", "")) + " " + str(f.get("description", "")))
        notes_text = self._notes_summary(notes)
        corpus_parts.append(notes_text)
        corpus = " ".join(corpus_parts)

        # ── score patterns ─────────────────────────────────────────────────
        pattern_scores = {
            "slow_query":  _score_text(corpus, _SLOW_QUERY_PATTERNS),
            "pool":        _score_text(corpus, _POOL_PATTERNS),
            "lock":        _score_text(corpus, _LOCK_PATTERNS),
            "replication": _score_text(corpus, _REPLICATION_PATTERNS),
        }

        # Determine dominant DB issue type deterministically
        dominant = max(pattern_scores, key=lambda k: pattern_scores[k])
        dominant_score = pattern_scores[dominant]
        issue_type_map = {
            "slow_query":  "slow_query",
            "pool":        "connection_pool_exhaustion",
            "lock":        "lock_contention",
            "replication": "replication_lag",
        }
        db_issue_type = issue_type_map.get(dominant, "none") if dominant_score > 0 else "none"

        # ── metrics context ────────────────────────────────────────────────
        metric_findings = metrics_analysis.get("findings") or []
        metric_summary = "; ".join(
            str(f.get("description", f.get("metric_name", "")))
            for f in (metric_findings[:5] if metric_findings else [])
        ) or "No metric anomalies to correlate."

        # ── LLM enrichment ─────────────────────────────────────────────────
        enrichment: DatabaseAnalysisOutput | None = None
        if self.llm:
            try:
                enrichment = self.llm.generate_structured(
                    prompt=_build_db_prompt(
                        state, db_log_findings, metric_summary, notes_text, pattern_scores
                    ),
                    schema=DatabaseAnalysisOutput,
                    system_prompt=(
                        "You are a senior database reliability engineer with deep expertise "
                        "in PostgreSQL, MySQL, and distributed databases."
                    ),
                )
            except Exception as exc:
                logger.warning("[database_investigator] LLM failed: %s", exc)

        # ── build db_analysis ──────────────────────────────────────────────
        if enrichment:
            db_analysis = {
                "db_issue_type":          enrichment.db_issue_type,
                "affected_tables":        enrichment.affected_tables,
                "slow_query_indicators":  enrichment.slow_query_indicators,
                "connection_pool_status": enrichment.connection_pool_status,
                "root_cause_hypothesis":  enrichment.root_cause_hypothesis,
                "confidence":             enrichment.confidence,
                "summary":                enrichment.summary,
                "recommended_db_actions": enrichment.recommended_db_actions,
                "pattern_scores":         pattern_scores,
                "db_log_findings_count":  len(db_log_findings),
            }
            confidence = enrichment.confidence
            summary    = enrichment.summary
        else:
            # Deterministic fallback
            type_descriptions = {
                "slow_query":               "Slow query execution detected",
                "connection_pool_exhaustion": "Connection pool exhaustion detected",
                "lock_contention":          "Database lock contention detected",
                "replication_lag":          "Replication lag detected",
                "none":                     "No significant DB patterns detected",
            }
            summary = type_descriptions.get(db_issue_type, "DB analysis inconclusive")
            confidence = min(0.9, 0.3 + dominant_score * 0.2)
            db_analysis = {
                "db_issue_type":         db_issue_type,
                "affected_tables":       [],
                "slow_query_indicators": [],
                "connection_pool_status": "unknown",
                "root_cause_hypothesis": summary,
                "confidence":            confidence,
                "summary":               summary,
                "recommended_db_actions": [],
                "pattern_scores":        pattern_scores,
                "db_log_findings_count": len(db_log_findings),
            }

        # ── inter-agent notes ─────────────────────────────────────────────
        new_notes: list[AgentNote] = []
        if db_issue_type != "none":
            new_notes.append(self._post_note(
                from_agent=self.name,
                to_agent="root_cause_specialist",
                content=(
                    f"DB Investigation: Primary issue is {db_issue_type}. "
                    f"Confidence: {confidence:.0%}. Summary: {summary[:200]}"
                ),
                note_type="FINDING",
                priority="HIGH" if confidence > 0.6 else "MEDIUM",
                metadata={
                    "db_issue_type": db_issue_type,
                    "confidence":    confidence,
                    "pattern_scores": pattern_scores,
                },
            ))

        # ── working memory ─────────────────────────────────────────────────
        memory_update = {
            "db_issue_type": db_issue_type,
            "confidence":    confidence,
            "pattern_scores": pattern_scores,
            "timestamp":     datetime.now(timezone.utc).isoformat(),
        }

        finding = self._make_finding(
            agent_name=self.name,
            finding=summary[:200],
            confidence=confidence,
            reasoning=f"DB issue type: {db_issue_type}, pattern scores: {pattern_scores}",
        )

        from app.workflows.multi_agent.memory import agent_memory
        agent_memory.save_episode(self.name, {
            "db_issue_type": db_issue_type,
            "confidence":    confidence,
        })

        return {
            "db_analysis":    db_analysis,
            "agent_notes":    new_notes,
            "findings":       [finding],
            "_memory_update": memory_update,
        }


# singleton
database_investigator = DatabaseInvestigatorAgent()
