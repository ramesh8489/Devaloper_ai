from __future__ import annotations

import json
from typing import Any

from ai_engine.agents.base_agent import (
    AgentDefinition,
    AgentPermissionConfig,
    AgentTaskResult,
    AgentTaskSpec,
    AgentTaskStatus,
    BaseAgent,
)
from ai_engine.orchestration.contracts import SystemArchitectOutput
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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = SystemArchitectOutput

    def __init__(self, router: ModelRouter | None = None) -> None:
        super().__init__(router)

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        reqs = upstream_outputs.get("requirements_analyst", {})
        system_prompt = (
            "You are the System Architect Agent in an autonomous software development platform.\n"
            "Design the system architecture, topology, tech stack, core modules, and cross-cutting concerns.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:600]}\n\n"
            f"VERIFIED REQUIREMENTS:\n{json.dumps(reqs)[:600]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "architectural_pattern": "string",\n'
            '  "system_topology": "string",\n'
            '  "recommended_tech_stack": ["string"],\n'
            '  "core_modules": ["string"],\n'
            '  "cross_cutting_concerns": ["string"]\n'
            "}"
        )
        return system_prompt, user_prompt


