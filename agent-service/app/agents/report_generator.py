"""
Report Generator Agent
──────────────────────
Node 6 of 6 (terminal node).  Compiles all upstream findings into a structured,
exportable Root Cause Analysis report.

Consumes : all analysis fields + recommendation_result + recommendations + findings
Produces : rca_report (RcaReportOutput), completed_at

The ``rca_report`` dict stored in state is the serialised form of an
``RcaReport`` Pydantic model built by ``ReportBuilder``.  Callers can
obtain the Markdown or PDF renderings via the dedicated export endpoints:

  GET /api/v1/investigations/{id}/report/markdown
  GET /api/v1/investigations/{id}/report/pdf
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.agents.base import BaseAgent
from app.agents.report.builder import ReportBuilder
from app.llm.schemas import ExecutiveSummaryOutput
from app.workflows.state import InvestigationState

_builder = ReportBuilder()


class ReportGeneratorAgent(BaseAgent):
    name        = "report_generator"
    description = "Compiles all findings into a structured RCA report (Markdown + PDF)"

    def _execute(self, state: InvestigationState) -> dict[str, Any]:
        # ── gather context for LLM ────────────────────────────────────────────
        findings         = state.get("findings") or []
        title            = state.get("incident_title", "Untitled Incident")
        severity         = state.get("severity", "MEDIUM")
        rc_raw           = state.get("root_cause_analysis") or {}
        rec_result       = state.get("recommendation_result") or {}
        log_analysis     = state.get("log_analysis") or {}
        metrics_analysis = state.get("metrics_analysis") or {}

        rc_text       = (
            rc_raw.get("rootCause") or rc_raw.get("root_cause") or
            rc_raw.get("primary_cause", "Under investigation.")
        )
        rc_confidence = rc_raw.get("confidence", 0)
        factors       = rc_raw.get("contributing_factors") or []
        imm_count     = len(rec_result.get("immediate", []))
        st_count      = len(rec_result.get("short_term", []))
        lt_count      = len(rec_result.get("long_term", []))

        # ── LLM: generate executive summary ───────────────────────────────────
        llm_prompt = (
            f"Write an executive summary for a production RCA report.\n\n"
            f"Incident: {title} (severity={severity})\n"
            f"Root cause: {rc_text}\n"
            f"Confidence: {rc_confidence}%\n"
            f"Contributing factors:\n"
            + "\n".join(f"  • {f}" for f in factors[:4]) + "\n\n"
            f"Analysis coverage:\n"
            f"  • Log analysis: {log_analysis.get('summary', 'N/A')[:120]}\n"
            f"  • Metrics analysis: {metrics_analysis.get('summary', 'N/A')[:120]}\n"
            f"  • Recommendations: {imm_count} immediate, {st_count} short-term, "
            f"{lt_count} long-term actions\n\n"
            f"Write: a 3-paragraph executive summary for non-technical C-suite; "
            f"3–5 key technical findings; quantified business impact; "
            f"and 2–4 lessons learned."
        )
        llm_result: ExecutiveSummaryOutput | None = self.llm.generate_structured(
            prompt        = llm_prompt,
            schema        = ExecutiveSummaryOutput,
            system_prompt = (
                "You are a senior SRE writing a blameless post-mortem report "
                "for a production incident. Be clear, specific, and non-accusatory."
            ),
            agent_name    = self.name,
        )

        # ── build the structured report ────────────────────────────────────────
        report = _builder.build(dict(state))

        # Overlay LLM-authored executive summary if available
        if llm_result is not None and llm_result.executive_summary:
            from app.agents.report.types import RcaReport
            report = report.model_copy(update={
                "executive_summary": llm_result.executive_summary,
            })

        state_dict = report.to_state_dict()

        # Merge additional LLM fields into report state dict
        if llm_result is not None:
            if llm_result.key_findings:
                state_dict["key_findings"]    = llm_result.key_findings
            if llm_result.business_impact:
                state_dict["business_impact"] = llm_result.business_impact
            if llm_result.lessons_learned:
                state_dict["lessons_learned"] = llm_result.lessons_learned

        return {
            "rca_report":   state_dict,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
