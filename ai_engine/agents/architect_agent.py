from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)
from ai_engine.router.model_router import ModelRouter


class ArchitectAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.architect",
        name="Architect Agent",
        role="system_architect",
        description=(
            "Designs system architecture, module boundaries, API contracts, and technology stack "
            "blueprints from user requirements."
        ),
        allowed_tools=["read_requirements", "read_tree", "write_architecture_spec"],
        permissions=AgentPermissionConfig(
            can_read_files=True,
            can_write_files=False,
            can_propose_commands=False,
            can_execute_commands=False,
            requires_human_approval_for_writes=True,
        ),
        execution_metadata={"phase": "phase_3_autonomous_target"},
    )

    def __init__(self, router: ModelRouter | None = None) -> None:
        super().__init__(router)

    def prepare_task(self, spec: AgentTaskSpec) -> AgentTaskResult:
        return AgentTaskResult(
            task_id=spec.task_id,
            agent_id=self.definition.agent_id,
            status=AgentTaskStatus.NOT_IMPLEMENTED,
            summary=(
                "Architect Agent interface registered. Autonomous architecture generation "
                "is scheduled for Phase 3."
            ),
            metadata={"phase": "phase_1_foundation"},
        )

