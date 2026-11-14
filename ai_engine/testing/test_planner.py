"""AI Test Planning service generating structured test plans with strict Pydantic validation."""

from __future__ import annotations

import json
import logging
from typing import Any

from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
    GenerationResponse,
)
from ai_engine.router.model_router import ModelRouter
from ai_engine.testing.contracts import TestInventory, TestPlanDoc

logger = logging.getLogger(__name__)


class TestPlanner:
    """Generates structured test plans based on verified project inventory and model router."""

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router

    def generate_plan(
        self,
        project_name: str,
        inventory: TestInventory,
        project_description: str = "",
        model_id: str | None = None,
    ) -> TestPlanDoc:
        """Constructs an actionable test plan conforming strictly to TestPlanDoc."""
        # 1. Fallback deterministic baseline if no router configured
        if not self.router:
            return self._build_deterministic_plan(project_name, inventory)

        # 2. Formulate bounded AI prompt
        test_file_paths = [t.path for t in inventory.test_files[:15]]
        system_prompt = (
            "You are a Principal Test Automation Architect.\n"
            "Analyze the project's discovered test files, framework, and modules to produce a structured test plan.\n"
            "You must respond with ONLY a single valid JSON object strictly matching the required schema.\n"
            "Do not invent test files that do not exist. Respect verified inventory."
        )

        user_prompt = (
            f"PROJECT NAME: {project_name}\n"
            f"FRAMEWORK: {inventory.detected_framework.value} ({inventory.framework_version})\n"
            f"CONFIG FILES: {inventory.config_files}\n"
            f"DISCOVERED TEST FILES ({len(test_file_paths)}):\n{json.dumps(test_file_paths, indent=2)}\n"
            f"PROJECT SUMMARY: {project_description[:300]}\n\n"
            "Generate a JSON object with this EXACT structure:\n"
            "{\n"
            f'  "project_name": "{project_name}",\n'
            f'  "detected_framework": "{inventory.detected_framework.value}",\n'
            '  "test_files": ["list of discovered test file paths"],\n'
            '  "modules_to_test": ["list of main application modules/components to verify"],\n'
            '  "unit_test_targets": ["list of unit test targets or suites"],\n'
            '  "integration_test_targets": ["list of integration test targets"],\n'
            '  "edge_cases": ["critical boundary and failure cases to test"],\n'
            '  "suggested_execution_order": ["ordered list of test files or suites"],\n'
            '  "required_dependencies": ["dependencies needed by test framework"],\n'
            '  "known_limitations": ["e.g. tests requiring live external services or network access"]\n'
            "}"
        )

        try:
            req = GenerationRequest(
                messages=[
                    ChatMessage(role="system", content=system_prompt),
                    ChatMessage(role="user", content=user_prompt),
                ],
                model_id=model_id,
                temperature=0.2,
                max_tokens=1500,
            )
            response: GenerationResponse = self.router.generate(req)
            content = response.content.strip()

            # Clean markdown codeblocks if model wrapped output
            if content.startswith("```"):
                content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content.rsplit("\n", 1)[0]
            content = content.strip()
            if content.startswith("json"):
                content = content[4:].strip()

            data = json.loads(content)
            # Validate with Pydantic
            return TestPlanDoc(
                project_name=data.get("project_name") or project_name,
                detected_framework=data.get("detected_framework") or inventory.detected_framework.value,
                test_files=data.get("test_files") or test_file_paths,
                modules_to_test=data.get("modules_to_test") or ["core_services"],
                unit_test_targets=data.get("unit_test_targets") or test_file_paths,
                integration_test_targets=data.get("integration_test_targets") or [],
                edge_cases=data.get("edge_cases") or ["Invalid input handling", "Boundary values"],
                suggested_execution_order=data.get("suggested_execution_order") or test_file_paths,
                required_dependencies=data.get("required_dependencies") or [inventory.detected_framework.value],
                known_limitations=data.get("known_limitations") or ["Executed in isolated networkless container"],
            )
        except Exception as exc:
            logger.warning("AI test planning failed or returned invalid JSON (%s); using deterministic baseline.", exc)
            return self._build_deterministic_plan(project_name, inventory)

    def _build_deterministic_plan(self, project_name: str, inventory: TestInventory) -> TestPlanDoc:
        test_files = [t.path for t in inventory.test_files]
        return TestPlanDoc(
            project_name=project_name,
            detected_framework=inventory.detected_framework.value,
            test_files=test_files,
            modules_to_test=["application_core"],
            unit_test_targets=test_files,
            integration_test_targets=[],
            edge_cases=["Input boundary validation", "Exception handling"],
            suggested_execution_order=test_files,
            required_dependencies=[inventory.detected_framework.value],
            known_limitations=[
                "Isolated Docker execution with --network=none.",
                "Tests requiring live external databases or cloud APIs must be mocked.",
            ],
        )
