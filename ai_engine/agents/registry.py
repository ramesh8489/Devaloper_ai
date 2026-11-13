"""Central registry of all 10 DevForge AI agent interfaces."""

from __future__ import annotations

from ai_engine.agents.architect_agent import ArchitectAgent
from ai_engine.agents.base_agent import AgentDefinition, BaseAgent
from ai_engine.agents.developer_agent import (
    BackendDeveloperAgent,
    DatabaseAgent,
    FrontendDeveloperAgent,
)
from ai_engine.agents.planner_agent import PlannerAgent
from ai_engine.agents.specialized_agents import (
    DebuggerAgent,
    DevOpsAgent,
    DocumentationAgent,
    SecurityReviewerAgent,
)
from ai_engine.agents.tester_agent import TesterAgent
from ai_engine.router.model_router import ModelRouter

AGENT_CLASSES: list[type[BaseAgent]] = [
    ArchitectAgent,
    PlannerAgent,
    FrontendDeveloperAgent,
    BackendDeveloperAgent,
    DatabaseAgent,
    TesterAgent,
    DebuggerAgent,
    SecurityReviewerAgent,
    DocumentationAgent,
    DevOpsAgent,
]


def create_default_agent_registry(router: ModelRouter | None = None) -> dict[str, BaseAgent]:
    agents: dict[str, BaseAgent] = {}
    for cls in AGENT_CLASSES:
        instance = cls(router=router)
        agents[instance.definition.agent_id] = instance
    return agents


def list_agent_definitions() -> list[AgentDefinition]:
    return [cls.definition for cls in AGENT_CLASSES]

