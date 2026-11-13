from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)


class DebuggerAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.debugger",
        name="Debugger Agent",
        role="diagnostics_debugger",
        description="Analyzes stack traces, failing test logs, and runtime errors to propose targeted fixes.",
        allowed_tools=["read_file", "read_execution_logs", "propose_patch"],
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
            summary="Debugger Agent interface registered. Autonomous debugging activates in Phase 3.",
            metadata={"phase": "phase_1_foundation"},
        )


class SecurityReviewerAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.security_reviewer",
        name="Security Reviewer Agent",
        role="application_security_reviewer",
        description=(
            "Audits code for OWASP Top 10 flaws, secret leakage, broken access control, "
            "and unsafe container or filesystem patterns."
        ),
        allowed_tools=["read_file", "search_code", "read_dependencies", "emit_security_report"],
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
            summary="Security Reviewer Agent interface registered. Autonomous security audits activate in Phase 3.",
            metadata={"phase": "phase_1_foundation"},
        )


class DocumentationAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.documentation",
        name="Documentation Agent",
        role="technical_writer",
        description="Produces API docs, architecture notes, setup guides, and inline docstrings.",
        allowed_tools=["read_file", "propose_markdown_doc"],
        permissions=AgentPermissionConfig(
            can_read_files=True,
            can_write_files=True,
            requires_human_approval_for_writes=True,
        ),
        execution_metadata={"phase": "phase_3_autonomous_target"},
    )

    def prepare_task(self, spec: AgentTaskSpec) -> AgentTaskResult:
        return AgentTaskResult(
            task_id=spec.task_id,
            agent_id=self.definition.agent_id,
            status=AgentTaskStatus.NOT_IMPLEMENTED,
            summary="Documentation Agent interface registered. Autonomous documentation activates in Phase 3.",
            metadata={"phase": "phase_1_foundation"},
        )


class DevOpsAgent(BaseAgent):
    definition = AgentDefinition(
        agent_id="agent.devops",
        name="DevOps Agent",
        role="devops_engineer",
        description=(
            "Prepares Dockerfiles, CI workflows, environment templates, and isolated sandbox configs "
            "subject to strict non-privileged security policies."
        ),
        allowed_tools=["read_file", "propose_container_spec", "validate_docker_policy"],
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
            summary="DevOps Agent interface registered. Autonomous DevOps workflows activate in Phase 3.",
            metadata={"phase": "phase_1_foundation"},
        )

