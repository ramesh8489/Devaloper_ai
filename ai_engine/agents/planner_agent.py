from __future__ import annotations

from typing import Any

from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)
from ai_engine.orchestration.contracts import ProjectManagerScopeOutput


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = ProjectManagerScopeOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        system_prompt = (
            "You are the Project Manager Agent in an autonomous software development platform.\n"
            "Analyze the project idea and determine scope, complexity, and milestones.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:1000]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "project_title": "string",\n'
            '  "project_domain": "string",\n'
            '  "estimated_complexity": "small | medium | high",\n'
            '  "orchestration_scope": "string",\n'
            '  "initial_risks": ["string"],\n'
            '  "key_milestones": ["string"]\n'
            "}"
        )
        return system_prompt, user_prompt


