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
from ai_engine.orchestration.contracts import QAEngineerOutput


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
        execution_metadata={"phase": "phase_3_active"},
    )
    schema_cls = QAEngineerOutput

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        reqs = upstream_outputs.get("requirements_analyst", {})
        backend = upstream_outputs.get("backend_developer", {})
        system_prompt = (
            "You are the QA Engineer Agent in an autonomous software development platform.\n"
            "Design the test plan, unit tests, integration tests, acceptance criteria, and verification commands.\n"
            "Respond with ONLY a single valid JSON object. No markdown backticks or commentary outside JSON."
        )
        user_prompt = (
            f"PROJECT IDEA:\n{project_idea.strip()[:500]}\n\n"
            f"MVP REQUIREMENTS:\n{json.dumps(reqs.get('mvp_feature_set', []))[:300]}\n\n"
            f"BACKEND ENDPOINTS:\n{json.dumps(backend.get('rest_endpoints', []))[:300]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "unit_testing_plan": ["string"],\n'
            '  "integration_testing_plan": ["string"],\n'
            '  "e2e_acceptance_criteria": ["string"],\n'
            '  "performance_and_load_benchmarks": ["string"],\n'
            '  "verification_commands": ["string"]\n'
            "}"
        )
        return system_prompt, user_prompt


