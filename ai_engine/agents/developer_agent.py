from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)


class FrontendDeveloperAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.frontend_dev",
        name="Frontend Developer Agent",
        role="frontend_developer",
        description=(
            "Builds React/TypeScript UI components, routing, state management, and API clients "
            "inside approved workspace boundaries."
        ),
        allowed_tools=["read_file", "search_code", "propose_patch", "run_frontend_build"],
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
                "Frontend Developer Agent interface registered. Autonomous code generation "
                "is scheduled for Phase 3."
            ),
            metadata={"phase": "phase_1_foundation"},
        )


class BackendDeveloperAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.backend_dev",
        name="Backend Developer Agent",
        role="backend_developer",
        description=(
            "Implements REST/WebSocket APIs, service layers, serializers, authentication, "
            "and business logic."
        ),
        allowed_tools=["read_file", "search_code", "propose_patch", "propose_test_run"],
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
                "Backend Developer Agent interface registered. Autonomous backend synthesis "
                "is scheduled for Phase 3."
            ),
            metadata={"phase": "phase_1_foundation"},
        )


class DatabaseAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.database",
        name="Database Agent",
        role="database_architect",
        description=(
            "Designs normalized schemas, indexes, constraints, and reversible migrations "
            "for PostgreSQL and Django ORM."
        ),
        allowed_tools=["read_schema", "propose_migration", "validate_constraints"],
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
                "Database Agent interface registered. Autonomous schema generation "
                "is scheduled for Phase 3."
            ),
            metadata={"phase": "phase_1_foundation"},
        )

