"""
Recommendation Engine
─────────────────────
Converts the static knowledge-base entries into ranked ``Recommendation``
objects enriched with evidence-derived rationale from the upstream agents.

Pipeline
--------
1. Resolve the correct ``RecommendationSet`` for the detected scenario.
2. Instantiate ``Recommendation`` objects from the raw dicts.
3. Derive a context-aware ``rationale`` string from:
     • metric findings (current vs baseline values)
     • log findings (pattern counts)
     • root-cause analysis (winning hypothesis)
4. Compute ``impact_score = confidence × 0.40 + priority_weight × 0.35 + impact_weight × 0.25``
5. Sort within each tier by ``impact_score`` (descending).
6. Apply severity escalation: CRITICAL incidents → top IMMEDIATE item gets priority="CRITICAL".
7. Append a universal post-mortem / observability recommendation if missing.
8. Produce a ``RecommendationResult`` with both the 3-tier structure and the legacy flat list.
"""

from __future__ import annotations

import itertools
from typing import Any

from app.agents.recommendation.generator import RECOMMENDATION_KB, RecommendationSet
from app.agents.recommendation.types import (
    EFFORT_LABELS,
    Recommendation,
    RecommendationResult,
)

# ── ID generation ─────────────────────────────────────────────────────────────

_CATEGORY_PREFIX = {"IMMEDIATE": "imm", "SHORT_TERM": "st", "LONG_TERM": "lt"}


def _make_id(category: str, seq: int) -> str:
    return f"{_CATEGORY_PREFIX.get(category, 'rec')}-{seq:03d}"


# ── Rationale builder ─────────────────────────────────────────────────────────

def _build_rationale(
    root_cause:      dict[str, Any],
    log_analysis:    dict[str, Any],
    metrics_analysis: dict[str, Any],
) -> str:
    """
    Construct a one-sentence evidence snippet to attach to every recommendation,
    giving engineers immediate context for why the fix is recommended.
    """
    parts: list[str] = []

    # Root-cause statement (truncated)
    rc = root_cause.get("rootCause") or root_cause.get("root_cause") or root_cause.get("primary_cause", "")
    if rc:
        parts.append(rc[:90] + ("…" if len(rc) > 90 else ""))

    # Top metric finding
    for f in (metrics_analysis.get("findings") or [])[:3]:
        if f.get("type") not in (None, "correlation") and f.get("change_pct") is not None:
            metric = f.get("metric_name", "metric")
            cur    = f.get("current_value")
            chg    = f.get("change_pct")
            if cur is not None and chg is not None:
                parts.append(f"{metric}: {cur} ({chg:+.0f}% vs baseline)")
            break

    # Top log finding
    for f in (log_analysis.get("findings") or [])[:3]:
        count = f.get("count", 0)
        if count > 0:
            parts.append(f"{f.get('type', 'error')} ×{count}")
            break

    if not parts:
        return "Based on incident analysis and observed failure patterns."

    label = "Based on: " if len(parts) > 1 else ""
    return label + "; ".join(parts)


# ── Recommendation instantiation ──────────────────────────────────────────────

def _build_recommendation(
    raw:      dict[str, Any],
    category: str,
    seq:      int,
    rationale: str,
) -> Recommendation:
    priority   = raw.get("priority", "MEDIUM")
    impact     = raw.get("impact", priority)
    confidence = float(raw.get("confidence", 0.80))
    score      = Recommendation.compute_impact_score(confidence, priority, impact)

    return Recommendation(
        id               = _make_id(category, seq),
        category         = category,  # type: ignore[arg-type]
        priority         = priority,  # type: ignore[arg-type]
        impact           = impact,    # type: ignore[arg-type]
        title            = raw["title"],
        description      = raw["description"],
        action_items     = raw["action_items"],
        estimated_effort = raw.get("estimated_effort") or EFFORT_LABELS.get(category, "hours"),
        rationale        = rationale,
        confidence       = confidence,
        impact_score     = score,
        tags             = raw.get("tags", []),
    )


# ── Universal observability recommendation ────────────────────────────────────

_POSTMORTEM_REC: dict[str, Any] = {
    "priority":        "MEDIUM",
    "impact":          "HIGH",
    "title":           "Run a blameless post-mortem and update runbooks",
    "description": (
        "This incident revealed gaps in observability and/or runbook coverage. "
        "A blameless post-mortem within 48 hours captures lessons and drives prevention."
    ),
    "action_items": [
        "Schedule post-mortem within 48 h of incident resolution",
        "Document timeline, contributing factors, and detection gap",
        "Add Grafana dashboards for RED metrics of affected service",
        "Write / update runbook for this failure mode with step-by-step remediation",
        "Add Prometheus alert for each missing detection gap identified",
    ],
    "estimated_effort": "hours to 2 days",
    "confidence":       0.94,
    "tags":             ["post-mortem", "observability", "runbook"],
}


# ─────────────────────────────────────────────────────────────────────────────
# Engine
# ─────────────────────────────────────────────────────────────────────────────

class RecommendationEngine:
    """
    Converts the knowledge-base recommendation sets into a ranked
    ``RecommendationResult``.

    Usage::

        engine = RecommendationEngine()

        result = engine.generate(
            scenario         = "database",
            severity         = "CRITICAL",
            root_cause       = rca_state_dict,
            log_analysis     = log_state_dict,
            metrics_analysis = metrics_state_dict,
        )
    """

    def generate(
        self,
        scenario:         str,
        severity:         str = "HIGH",
        root_cause:       dict[str, Any] | None = None,
        log_analysis:     dict[str, Any] | None = None,
        metrics_analysis: dict[str, Any] | None = None,
    ) -> RecommendationResult:
        rca  = root_cause       or {}
        la   = log_analysis     or {}
        ma   = metrics_analysis or {}

        rec_set = self._resolve_set(scenario)
        rationale = _build_rationale(rca, la, ma)

        # 1. Instantiate tiers
        imm = self._build_tier(rec_set.immediate,  "IMMEDIATE",  rationale)
        st  = self._build_tier(rec_set.short_term, "SHORT_TERM", rationale)
        lt  = self._build_tier(rec_set.long_term,  "LONG_TERM",  rationale)

        # 2. Severity escalation
        if severity.upper() == "CRITICAL" and imm:
            top = imm[0]
            imm[0] = top.model_copy(update={
                "priority":         "CRITICAL",
                "estimated_effort": "< 30 minutes",
            })

        # 3. Append post-mortem to long-term if not already covered
        has_postmortem = any(
            "post-mortem" in (r.tags or []) or "post-mortem" in r.title.lower()
            for r in lt
        )
        if not has_postmortem:
            pm = _build_recommendation(_POSTMORTEM_REC, "LONG_TERM", len(lt) + 1, rationale)
            lt.append(pm)

        # 4. Re-sort each tier by impact_score descending
        imm = sorted(imm, key=lambda r: r.impact_score, reverse=True)
        st  = sorted(st,  key=lambda r: r.impact_score, reverse=True)
        lt  = sorted(lt,  key=lambda r: r.impact_score, reverse=True)

        # 5. Flat sorted list (backward compat)
        flat = sorted(
            itertools.chain(imm, st, lt),
            key=lambda r: (
                {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}.get(r.priority, 4),
                -r.impact_score,
            ),
        )

        # 6. Summary
        summary = self._build_summary(imm, st, lt, rca)

        return RecommendationResult(
            immediate        = imm,
            short_term       = st,
            long_term        = lt,
            recommendations  = flat,
            summary          = summary,
            scenario         = scenario,
            total_count      = len(imm) + len(st) + len(lt),
            immediate_count  = len(imm),
            short_term_count = len(st),
            long_term_count  = len(lt),
        )

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _resolve_set(scenario: str) -> RecommendationSet:
        """Look up the scenario in the KB; fall back to service_degradation."""
        return RECOMMENDATION_KB.get(scenario, RECOMMENDATION_KB["service_degradation"])

    @staticmethod
    def _build_tier(
        raw_list:  list[dict[str, Any]],
        category:  str,
        rationale: str,
    ) -> list[Recommendation]:
        return [
            _build_recommendation(raw, category, i + 1, rationale)
            for i, raw in enumerate(raw_list)
        ]

    @staticmethod
    def _build_summary(
        imm: list[Recommendation],
        st:  list[Recommendation],
        lt:  list[Recommendation],
        rca: dict[str, Any],
    ) -> str:
        total = len(imm) + len(st) + len(lt)
        crit  = sum(1 for r in itertools.chain(imm, st, lt) if r.priority == "CRITICAL")
        top_title = imm[0].title if imm else (st[0].title if st else "")
        rc_snippet = (rca.get("root_cause") or rca.get("rootCause") or "")[:60]
        return (
            f"Generated {total} recommendations ({len(imm)} immediate, "
            f"{len(st)} short-term, {len(lt)} long-term). "
            f"{crit} CRITICAL action(s). "
            + (f"Top priority: {top_title}. " if top_title else "")
            + (f"Root cause: {rc_snippet}…" if rc_snippet else "")
        )
