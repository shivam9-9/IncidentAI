"""
Agent Registry — central catalogue of all investigation agents.

Each agent is registered once at startup.  The registry exposes:
  - ``get(name)``     → returns the agent instance (raises KeyError if missing)
  - ``list_agents()`` → returns metadata for the API /agents endpoint
  - ``names``         → ordered list of agent names in pipeline order
"""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.incident_analyzer     import IncidentAnalyzerAgent
from app.agents.log_analyzer          import LogAnalyzerAgent
from app.agents.metrics_analyzer      import MetricsAnalyzerAgent
from app.agents.root_cause_analyzer   import RootCauseAnalyzerAgent
from app.agents.recommendation_generator import RecommendationGeneratorAgent
from app.agents.report_generator      import ReportGeneratorAgent

# Pipeline order — also defines graph edge order
PIPELINE_ORDER: list[str] = [
    "incident_analyzer",
    "log_analyzer",
    "metrics_analyzer",
    "root_cause_analyzer",
    "recommendation_generator",
    "report_generator",
]


class AgentRegistry:
    """Central registry for all investigation agents."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        for agent in [
            IncidentAnalyzerAgent(),
            LogAnalyzerAgent(),
            MetricsAnalyzerAgent(),
            RootCauseAnalyzerAgent(),
            RecommendationGeneratorAgent(),
            ReportGeneratorAgent(),
        ]:
            self.register(agent)

    def register(self, agent: BaseAgent) -> None:
        self._agents[agent.name] = agent

    def get(self, name: str) -> BaseAgent:
        if name not in self._agents:
            raise KeyError(f"Agent not found: '{name}'. Available: {list(self._agents)}")
        return self._agents[name]

    @property
    def names(self) -> list[str]:
        return [n for n in PIPELINE_ORDER if n in self._agents]

    def list_agents(self) -> list[dict[str, str]]:
        return [
            {
                "name":        name,
                "description": self._agents[name].description,
            }
            for name in self.names
        ]


agent_registry = AgentRegistry()
