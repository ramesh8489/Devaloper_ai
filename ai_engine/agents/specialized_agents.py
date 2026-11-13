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
    CodeReviewerOutput,
    DevOpsEngineerOutput,
    RequirementsAnalystOutput,
    SecurityAnalystOutput,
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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = RequirementsAnalystOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        scope = upstream_outputs.get("project_manager", {})
        system_prompt = (
            "You are the Requirements Analyst & Documentation Agent in an autonomous software development platform.\n"
            "Extract and document functional, non-functional requirements, personas, and MVP features.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:600]}\n\n"
            f"PROJECT SCOPE:\n{json.dumps(scope)[:500]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "core_functional_requirements": ["string"],\n'
            '  "non_functional_requirements": ["string"],\n'
            '  "user_personas": ["string"],\n'
            '  "mvp_feature_set": ["string"],\n'
            '  "constraints_and_assumptions": ["string"]\n'
            "}"
        )
        return system_prompt, user_prompt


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = SecurityAnalystOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        arch = upstream_outputs.get("system_architect", {})
        backend = upstream_outputs.get("backend_developer", {})
        system_prompt = (
            "You are the Security Reviewer Agent in an autonomous software development platform.\n"
            "Perform threat modeling, RBAC specification, OWASP mitigations, and data protection analysis.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:500]}\n\n"
            f"ARCHITECTURE:\n{json.dumps(arch)[:400]}\n\n"
            f"BACKEND:\n{json.dumps(backend)[:400]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "threat_assessment": ["string"],\n'
            '  "authentication_and_rbac_controls": ["string"],\n'
            '  "data_protection_and_encryption": ["string"],\n'
            '  "owasp_mitigations": ["string"],\n'
            '  "local_privacy_guarantees": "string"\n'
            "}"
        )
        return system_prompt, user_prompt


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = DevOpsEngineerOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        arch = upstream_outputs.get("system_architect", {})
        db = upstream_outputs.get("database_architect", {})
        system_prompt = (
            "You are the DevOps Agent in an autonomous software development platform.\n"
            "Design the container specs, environment variables, CI/CD stages, and health checks.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:500]}\n\n"
            f"TECH STACK:\n{json.dumps(arch.get('recommended_tech_stack', []))[:300]}\n\n"
            f"DATABASE:\n{json.dumps(db.get('database_engine', 'PostgreSQL'))[:200]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "container_specification": "string",\n'
            '  "environment_variables_spec": ["string"],\n'
            '  "ci_cd_pipeline_stages": ["string"],\n'
            '  "monitoring_and_health_checks": ["string"],\n'
            '  "backup_and_recovery_strategy": "string"\n'
            "}"
        )
        return system_prompt, user_prompt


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = CodeReviewerOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        arch = upstream_outputs.get("system_architect", {})
        sec = upstream_outputs.get("security_analyst", {})
        system_prompt = (
            "You are the Code Reviewer & Diagnostics Debugger Agent in an autonomous software development platform.\n"
            "Review the entire blueprint for architectural inconsistencies, technical debt, and risks.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:500]}\n\n"
            f"SYSTEM ARCHITECTURE:\n{json.dumps(arch)[:400]}\n\n"
            f"SECURITY POSTURE:\n{json.dumps(sec)[:400]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "review_status": "string",\n'
            '  "identified_inconsistencies": ["string"],\n'
            '  "missing_specifications": ["string"],\n'
            '  "technical_debt_and_risk_factors": ["string"],\n'
            '  "approval_summary": "string"\n'
            "}"
        )
        return system_prompt, user_prompt


