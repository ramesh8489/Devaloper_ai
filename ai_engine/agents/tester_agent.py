from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)


class TesterAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.tester",
        name="Tester Agent",
        role="qa_engineer",
        description=(
            "Generates unit, integration, and end-to-end test suites and verifies execution "
            "inside isolated Docker sandboxes."
        ),
        allowed_tools=["read_file", "propose_test_file", "propose_sandbox_test_run"],
        permissions=AgentPermissionConfig(
            can_read_files=True,
            can_write_files=True,
            can_propose_commands=True,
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
                "Tester Agent interface registered. Autonomous test execution "
                "is scheduled for Phase 3."
            ),
            metadata={"phase": "phase_1_foundation"},
        )

