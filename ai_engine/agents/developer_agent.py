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
from ai_engine.orchestration.contracts import (
    BackendDeveloperOutput,
    DatabaseArchitectOutput,
    FrontendDeveloperOutput,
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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = FrontendDeveloperOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        arch = upstream_outputs.get("system_architect", {})
        system_prompt = (
            "You are the Frontend Developer Agent in an autonomous software development platform.\n"
            "Design the UI framework, pages, routes, component hierarchy, and state management.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:600]}\n\n"
            f"SYSTEM ARCHITECTURE:\n{json.dumps(arch)[:600]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "ui_framework_and_libraries": ["string"],\n'
            '  "pages_and_routes": ["string"],\n'
            '  "component_hierarchy": ["string"],\n'
            '  "state_management_strategy": "string",\n'
            '  "responsive_design_strategy": "string"\n'
            "}"
        )
        return system_prompt, user_prompt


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = BackendDeveloperOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        arch = upstream_outputs.get("system_architect", {})
        system_prompt = (
            "You are the Backend Developer Agent in an autonomous software development platform.\n"
            "Design the backend services, REST endpoints, WebSocket channels, and authentication flow.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:600]}\n\n"
            f"SYSTEM ARCHITECTURE:\n{json.dumps(arch)[:600]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "server_framework_and_services": ["string"],\n'
            '  "rest_endpoints": ["string"],\n'
            '  "websocket_channels": ["string"],\n'
            '  "authentication_and_jwt_flow": "string",\n'
            '  "business_logic_modules": ["string"]\n'
            "}"
        )
        return system_prompt, user_prompt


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = DatabaseArchitectOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        arch = upstream_outputs.get("system_architect", {})
        backend = upstream_outputs.get("backend_developer", {})
        system_prompt = (
            "You are the Database Architect Agent in an autonomous software development platform.\n"
            "Design the database engine, relational entities, relationships, indexes, and integrity constraints.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:500]}\n\n"
            f"SYSTEM ARCHITECTURE:\n{json.dumps(arch)[:400]}\n\n"
            f"BACKEND ENDPOINTS & SERVICES:\n{json.dumps(backend)[:400]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "database_engine": "string",\n'
            '  "entities_and_attributes": ["string"],\n'
            '  "relationships_and_foreign_keys": ["string"],\n'
            '  "indexes_and_optimizations": ["string"],\n'
            '  "data_integrity_constraints": ["string"]\n'
            "}"
        )
        return system_prompt, user_prompt


