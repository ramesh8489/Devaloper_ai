from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)


class PlannerAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.planner",
        name="Planner Agent",
        role="execution_planner",
        description=(
            "Breaks down architectural blueprints into ordered implementation milestones, "
            "dependency graphs, and verifiable acceptance tasks."
        ),
        allowed_tools=["read_requirements", "read_architecture_spec", "create_task_plan"],
        permissions=AgentPermissionConfig(
            can_read_files=True,
            can_write_files=False,
            requires_human_approval_for_writes=True,
        ),
        execution_metadata={"phase": "phase_3_autonomous_target"},
    )

    def prepare_task(self, spec: AgentTaskSpec) -> AgentTaskResult:
        return AgentTaskResult(
            task_id=spec.task_id,
            agent_id=self.definition.agent_id,
            status=AgentTaskStatus.NOT_IMPLEMENTED,
            summary=(
                "Planner Agent interface registered. Autonomous task decomposition "
                "is scheduled for Phase 3."
            ),
            metadata={"phase": "phase_1_foundation"},
        )

