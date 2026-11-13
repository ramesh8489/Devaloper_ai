"""Multi-agent orchestration interface (Phase 1 foundation, LangGraph-ready)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from ai_engine.agents.base_agent import AgentTaskResult, AgentTaskSpec, AgentTaskStatus, BaseAgent
from ai_engine.agents.registry import create_default_agent_registry
from ai_engine.router.model_router import ModelRouter


@dataclass
class TrackedTask:
    spec: AgentTaskSpec
    status: AgentTaskStatus
    result: AgentTaskResult | None = None
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class AgentOrchestrator:
    """
    Coordinates task assignment and status tracking across registered AI agents.

    Note: Autonomous multi-agent graph execution is reserved for Phase 3.
    In Phase 1, this orchestrator validates agent assignments, tracks task state,
    and ensures clean separation from Django views.
    """

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router or ModelRouter()
        self.agents: dict[str, BaseAgent] = create_default_agent_registry(self.router)
        self._tasks: dict[str, TrackedTask] = {}

    def list_agents(self) -> list[dict]:
        return [agent.describe().model_dump() for agent in self.agents.values()]

    def assign_task(
        self,
        *,
        project_id: str,
        agent_id: str,
        title: str,
        instructions: str,
        input_context: dict | None = None,
    ) -> TrackedTask:
        agent = self.agents.get(agent_id)
        if agent is None:
            raise KeyError(f"Unknown agent_id '{agent_id}'.")

        task_id = str(uuid4())
        spec = AgentTaskSpec(
            task_id=task_id,
            project_id=project_id,
            agent_id=agent_id,
            title=title,
            instructions=instructions,
            input_context=input_context or {},
        )
        result = agent.prepare_task(spec)
        tracked = TrackedTask(spec=spec, status=result.status, result=result)
        self._tasks[task_id] = tracked
        return tracked

    def get_task(self, task_id: str) -> TrackedTask | None:
        return self._tasks.get(task_id)

    def list_tasks(self, project_id: str | None = None) -> list[TrackedTask]:
        tasks = list(self._tasks.values())
        if project_id is not None:
            tasks = [t for t in tasks if t.spec.project_id == project_id]
        return tasks

