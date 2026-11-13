"""Autonomous Multi-Agent Orchestration Engine.

Coordinates the 10 specialized DevForge AI agents sequentially to transform
a user's project idea into a verified technical architecture and prioritized
development task breakdown. Optimized for resource-constrained developer hardware.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Callable

from ai_engine.agents.base_agent import BaseAgent
from ai_engine.agents.registry import create_default_agent_registry
from ai_engine.intelligence.development_planner import PlanTaskItem
from ai_engine.intelligence.requirements_analyzer import extract_json_object
from ai_engine.orchestration.contracts import (
    BackendDeveloperOutput,
    CodeReviewerOutput,
    ConsolidatedWorkflowResult,
    DatabaseArchitectOutput,
    DevOpsEngineerOutput,
    FrontendDeveloperOutput,
    ProjectManagerScopeOutput,
    QAEngineerOutput,
    RequirementsAnalystOutput,
    SecurityAnalystOutput,
    SystemArchitectOutput,
)
from ai_engine.providers.base import (
    AIExecutionMode,
    ChatMessage,
    GenerationRequest,
    ProviderError,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate

logger = logging.getLogger("devforge.orchestrator")


# Step definitions mapping step numbers to agent keys and schema types
ORCHESTRATION_STEPS = [
    {
        "step_number": 1,
        "agent_key": "agent.planner",
        "agent_role": "project_manager",
        "title": "Project Scope & Validation",
        "schema": ProjectManagerScopeOutput,
    },
    {
        "step_number": 2,
        "agent_key": "agent.documentation",
        "agent_role": "requirements_analyst",
        "title": "Requirements Analysis",
        "schema": RequirementsAnalystOutput,
    },
    {
        "step_number": 3,
        "agent_key": "agent.architect",
        "agent_role": "system_architect",
        "title": "System Architecture Design",
        "schema": SystemArchitectOutput,
    },
    {
        "step_number": 4,
        "agent_key": "agent.frontend_dev",
        "agent_role": "frontend_developer",
        "title": "Frontend Implementation Plan",
        "schema": FrontendDeveloperOutput,
    },
    {
        "step_number": 5,
        "agent_key": "agent.backend_dev",
        "agent_role": "backend_developer",
        "title": "Backend Services & API Plan",
        "schema": BackendDeveloperOutput,
    },
    {
        "step_number": 6,
        "agent_key": "agent.database",
        "agent_role": "database_architect",
        "title": "Database Schema & Integrity",
        "schema": DatabaseArchitectOutput,
    },
    {
        "step_number": 7,
        "agent_key": "agent.security_reviewer",
        "agent_role": "security_analyst",
        "title": "Security & Threat Assessment",
        "schema": SecurityAnalystOutput,
    },
    {
        "step_number": 8,
        "agent_key": "agent.devops",
        "agent_role": "devops_engineer",
        "title": "DevOps & Infrastructure Plan",
        "schema": DevOpsEngineerOutput,
    },
    {
        "step_number": 9,
        "agent_key": "agent.tester",
        "agent_role": "qa_engineer",
        "title": "QA & Verification Strategy",
        "schema": QAEngineerOutput,
    },
    {
        "step_number": 10,
        "agent_key": "agent.debugger",
        "agent_role": "code_reviewer",
        "title": "Architecture & Plan Review",
        "schema": CodeReviewerOutput,
    },
]


def validate_task_dag(tasks: list[PlanTaskItem]) -> bool:
    """Validate that the list of tasks forms a strictly valid Directed Acyclic Graph (DAG)."""
    if not tasks:
        return True

    task_ids = {t.task_id for t in tasks}
    if len(task_ids) != len(tasks):
        return False  # Duplicate task IDs

    adj: dict[str, list[str]] = {t.task_id: [] for t in tasks}
    in_degree: dict[str, int] = {t.task_id: 0 for t in tasks}

    for t in tasks:
        for dep in t.dependencies:
            if dep not in task_ids:
                return False  # Referenced dependency doesn't exist
            adj[dep].append(t.task_id)
            in_degree[t.task_id] += 1

    # Kahn's algorithm for topological sorting / cycle detection
    queue = [tid for tid, deg in in_degree.items() if deg == 0]
    visited = 0

    while queue:
        curr = queue.pop(0)
        visited += 1
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    return visited == len(tasks)


class MultiAgentOrchestrationEngine:
    """Coordinates sequential multi-agent execution with bounded budgets and strict privacy."""

    def __init__(
        self,
        router: ModelRouter,
        candidates: list[RouteCandidate] | None = None,
        execution_mode: AIExecutionMode = AIExecutionMode.LOCAL_ONLY,
        preferred_model_id: str | None = None,
        cloud_code_consent: bool = False,
        max_context_chars: int = 3500,
    ) -> None:
        self.router = router
        self.execution_mode = execution_mode
        self.preferred_model_id = preferred_model_id or "qwen2.5-coder:1.5b"
        self.cloud_code_consent = cloud_code_consent
        self.max_context_chars = max_context_chars

        if candidates:
            self.candidates = candidates
        else:
            prov_dict = getattr(router, "_providers", {})
            if isinstance(prov_dict, dict) and prov_dict:
                self.candidates = [
                    RouteCandidate(
                        provider_id=pid,
                        model_id=self.preferred_model_id,
                        priority=0 if getattr(getattr(prov, "config", None), "is_local", True) else 20,
                        is_local=getattr(getattr(prov, "config", None), "is_local", True),
                    )
                    for pid, prov in prov_dict.items()
                ]
            else:
                self.candidates = [
                    RouteCandidate(
                        provider_id="default-provider",
                        model_id=self.preferred_model_id,
                        priority=0,
                        is_local=True,
                    )
                ]

        self.agents: dict[str, BaseAgent] = create_default_agent_registry(router=self.router)

    def build_step_prompt(
        self,
        step_number: int,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        """Generate targeted system prompt and user prompt bounded in length."""
        step_meta = ORCHESTRATION_STEPS[step_number - 1]
        role = step_meta["agent_role"]

        system_prompt = (
            f"You are the {role.replace('_', ' ').title()} in an autonomous software development platform.\n"
            "Analyze the project and upstream agent plans. Respond with ONLY a single valid JSON object.\n"
            "Do NOT include markdown formatting, markdown backticks, or explanatory prose outside the JSON."
        )

        user_content_parts = [f"PROJECT IDEA: {project_idea.strip()[:800]}"]

        if step_number == 1:
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"project_title": "string", "project_domain": "string", "estimated_complexity": "small|medium|high", '
                '"orchestration_scope": "string", "initial_risks": ["string"], "key_milestones": ["string"]}'
            )

        elif step_number == 2:
            scope = upstream_outputs.get("project_manager", {})
            user_content_parts.append(f"PROJECT MANAGER SCOPE: {json.dumps(scope)[:500]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"core_functional_requirements": ["string"], "non_functional_requirements": ["string"], '
                '"user_personas": ["string"], "mvp_feature_set": ["string"], "constraints_and_assumptions": ["string"]}'
            )

        elif step_number == 3:
            reqs = upstream_outputs.get("requirements_analyst", {})
            user_content_parts.append(f"VERIFIED REQUIREMENTS: {json.dumps(reqs)[:600]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"architectural_pattern": "string", "system_topology": "string", "recommended_tech_stack": ["string"], '
                '"core_modules": ["string"], "cross_cutting_concerns": ["string"]}'
            )

        elif step_number == 4:
            arch = upstream_outputs.get("system_architect", {})
            user_content_parts.append(f"SYSTEM ARCHITECTURE: {json.dumps(arch)[:600]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"ui_framework_and_libraries": ["string"], "pages_and_routes": ["string"], '
                '"component_hierarchy": ["string"], "state_management_strategy": "string", "responsive_design_strategy": "string"}'
            )

        elif step_number == 5:
            arch = upstream_outputs.get("system_architect", {})
            user_content_parts.append(f"SYSTEM ARCHITECTURE: {json.dumps(arch)[:600]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"server_framework_and_services": ["string"], "rest_endpoints": ["string"], '
                '"websocket_channels": ["string"], "authentication_and_jwt_flow": "string", "business_logic_modules": ["string"]}'
            )

        elif step_number == 6:
            backend = upstream_outputs.get("backend_developer", {})
            arch = upstream_outputs.get("system_architect", {})
            user_content_parts.append(f"TECH STACK & ARCHITECTURE: {json.dumps(arch)[:400]}")
            user_content_parts.append(f"BACKEND ENDPOINTS & MODULES: {json.dumps(backend)[:400]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"database_engine": "string", "entities_and_attributes": ["string"], '
                '"relationships_and_foreign_keys": ["string"], "indexes_and_optimizations": ["string"], '
                '"data_integrity_constraints": ["string"]}'
            )

        elif step_number == 7:
            user_content_parts.append(f"ARCHITECTURE: {json.dumps(upstream_outputs.get('system_architect', {}))[:350]}")
            user_content_parts.append(f"BACKEND: {json.dumps(upstream_outputs.get('backend_developer', {}))[:350]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"threat_assessment": ["string"], "authentication_and_rbac_controls": ["string"], '
                '"data_protection_and_encryption": ["string"], "owasp_mitigations": ["string"], "local_privacy_guarantees": "string"}'
            )

        elif step_number == 8:
            user_content_parts.append(f"TECH STACK: {json.dumps(upstream_outputs.get('system_architect', {}).get('recommended_tech_stack', []))[:300]}")
            user_content_parts.append(f"DATABASE: {json.dumps(upstream_outputs.get('database_architect', {}).get('database_engine', 'PostgreSQL'))[:200]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"container_specification": "string", "environment_variables_spec": ["string"], '
                '"ci_cd_pipeline_stages": ["string"], "monitoring_and_health_checks": ["string"], "backup_and_recovery_strategy": "string"}'
            )

        elif step_number == 9:
            user_content_parts.append(f"REQUIREMENTS: {json.dumps(upstream_outputs.get('requirements_analyst', {}).get('mvp_feature_set', []))[:300]}")
            user_content_parts.append(f"BACKEND: {json.dumps(upstream_outputs.get('backend_developer', {}).get('rest_endpoints', []))[:300]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"unit_testing_plan": ["string"], "integration_testing_plan": ["string"], '
                '"e2e_acceptance_criteria": ["string"], "performance_and_load_benchmarks": ["string"], "verification_commands": ["string"]}'
            )

        elif step_number == 10:
            user_content_parts.append(f"SYSTEM SUMMARY: {json.dumps(upstream_outputs.get('system_architect', {}))[:400]}")
            user_content_parts.append(f"SECURITY SUMMARY: {json.dumps(upstream_outputs.get('security_analyst', {}))[:400]}")
            user_content_parts.append(
                "JSON format required with keys:\n"
                '{"review_status": "string", "identified_inconsistencies": ["string"], '
                '"missing_specifications": ["string"], "technical_debt_and_risk_factors": ["string"], "approval_summary": "string"}'
            )

        user_prompt = "\n\n".join(user_content_parts)[: self.max_context_chars]
        return system_prompt, user_prompt

    def execute_agent_step(
        self,
        step_number: int,
        project_idea: str,
        upstream_outputs: dict[str, Any],
        is_cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Execute a single agent step delegating directly to the registered specialist agent."""
        if is_cancelled and is_cancelled():
            raise InterruptedError("Workflow was cancelled by user.")

        step_meta = ORCHESTRATION_STEPS[step_number - 1]
        agent_key = step_meta["agent_key"]
        role = step_meta["agent_role"]

        agent = self.agents.get(agent_key)
        if not agent:
            agent = next((a for a in self.agents.values() if a.definition.role == role), None)

        if not agent:
            return {
                "step_number": step_number,
                "agent_role": role,
                "status": "failed",
                "output_data": {},
                "raw_output": "",
                "duration_seconds": 0.0,
                "retry_count": 0,
                "error_details": f"No registered agent found for key {agent_key}",
                "provider_used": "",
                "model_used": "",
            }

        res = agent.execute_orchestration_step(
            project_idea=project_idea,
            upstream_outputs=upstream_outputs,
            candidates=self.candidates,
            execution_mode=self.execution_mode,
            preferred_model_id=self.preferred_model_id,
            is_cancelled=is_cancelled,
            max_retries=2,
        )

        res["step_number"] = step_number
        res["agent_role"] = role
        return res

    def consolidate_results(
        self,
        workflow_id: str,
        project_idea: str,
        step_outputs: dict[str, Any],
    ) -> ConsolidatedWorkflowResult:
        """Consolidate agent outputs into dynamically generated, dependency-aware development tasks."""
        scope = step_outputs.get("project_manager", {})
        title = scope.get("project_title") or "Autonomous Software Project"
        domain = scope.get("project_domain") or "General Software"

        reqs = step_outputs.get("requirements_analyst", {})
        arch = step_outputs.get("system_architect", {})
        backend = step_outputs.get("backend_developer", {})
        frontend = step_outputs.get("frontend_developer", {})
        db = step_outputs.get("database_architect", {})
        sec = step_outputs.get("security_analyst", {})
        devops = step_outputs.get("devops_engineer", {})
        qa = step_outputs.get("qa_engineer", {})
        review = step_outputs.get("code_reviewer", {})

        tasks: list[PlanTaskItem] = []
        counter = 1

        db_engine = db.get("database_engine") or "PostgreSQL"
        entities = db.get("entities_and_attributes") or []
        db_task_ids: list[str] = []

        if entities:
            for ent in entities[:4]:
                tid = f"TASK-{counter:02d}"
                counter += 1
                db_task_ids.append(tid)
                tasks.append(
                    PlanTaskItem(
                        task_id=tid,
                        task_title=f"Design & Migrate Entity: {ent[:40]} ({db_engine})",
                        description=f"Create relational model, fields, and constraints for {ent} in {db_engine}.",
                        priority="high",
                        complexity="medium",
                        dependencies=[],
                        expected_output=f"Model definition, migration file for {ent[:30]}",
                        acceptance_criteria=[
                            f"Entity {ent[:30]} created with appropriate primary and foreign keys",
                            "Django ORM migration generated and verified",
                        ],
                        verification_steps=["python manage.py makemigrations", "python manage.py migrate", "python manage.py check"],
                    )
                )
        else:
            tid = f"TASK-{counter:02d}"
            counter += 1
            db_task_ids.append(tid)
            tasks.append(
                PlanTaskItem(
                    task_id=tid,
                    task_title=f"Initialize Database Schema & Engine ({db_engine})",
                    description=f"Configure {db_engine} database models and migrations.",
                    priority="high",
                    complexity="medium",
                    dependencies=[],
                    expected_output="Core database models and migrations",
                    acceptance_criteria=["Database engine connected", "Initial migrations applied cleanly"],
                    verification_steps=["python manage.py migrate", "python manage.py check"],
                )
            )

        # 2. Security & Authentication task
        sec_task_ids: list[str] = []
        rbac_items = sec.get("authentication_and_rbac_controls") or []
        sec_tid = f"TASK-{counter:02d}"
        counter += 1
        sec_task_ids.append(sec_tid)
        sec_desc = ", ".join(rbac_items[:2]) if rbac_items else "JWT authentication and RBAC"
        tasks.append(
            PlanTaskItem(
                task_id=sec_tid,
                task_title=f"Implement Security Controls & Auth ({sec_desc[:40]})",
                description=f"Implement security safeguards: {sec_desc}. Mitigate threats: {', '.join(sec.get('threat_assessment', ['OWASP Top 10'])[:2])}.",
                priority="high",
                complexity="medium",
                dependencies=list(db_task_ids),
                expected_output="Authentication middleware, JWT token verification, RBAC permissions",
                acceptance_criteria=[
                    "Authentication endpoints functional",
                    "Unauthorized requests rejected with 401",
                    "RBAC policies enforced on protected endpoints",
                ],
                verification_steps=["pytest backend/tests/ -k 'test_auth'"],
            )
        )

        # 3. Backend REST Endpoints tasks
        backend_task_ids: list[str] = []
        endpoints = backend.get("rest_endpoints") or []
        if endpoints:
            for ep in endpoints[:4]:
                tid = f"TASK-{counter:02d}"
                counter += 1
                backend_task_ids.append(tid)
                tasks.append(
                    PlanTaskItem(
                        task_id=tid,
                        task_title=f"Implement API Endpoint: {ep[:50]}",
                        description=f"Implement service logic and serializer for endpoint {ep}.",
                        priority="high",
                        complexity="medium",
                        dependencies=list(db_task_ids) + list(sec_task_ids),
                        expected_output=f"ViewSet, serializer, and URL route for {ep[:30]}",
                        acceptance_criteria=[
                            f"Endpoint {ep[:30]} handles requests with standard response envelope",
                            "Data validation rules active",
                        ],
                        verification_steps=["pytest backend/tests/ -k 'test_api'"],
                    )
                )
        else:
            tid = f"TASK-{counter:02d}"
            counter += 1
            backend_task_ids.append(tid)
            tasks.append(
                PlanTaskItem(
                    task_id=tid,
                    task_title="Implement Core Backend REST APIs",
                    description="Implement REST ViewSets, serializers, and business logic services.",
                    priority="high",
                    complexity="large",
                    dependencies=list(db_task_ids) + list(sec_task_ids),
                    expected_output="DRF ViewSets, serializers, and URL routes",
                    acceptance_criteria=["Core endpoints functional with standard responses"],
                    verification_steps=["pytest backend/tests/ -k 'test_api'"],
                )
            )

        # 4. Frontend UI Components / Pages tasks
        frontend_task_ids: list[str] = []
        pages = frontend.get("pages_and_routes") or []
        components = frontend.get("component_hierarchy") or []
        ui_targets = pages if pages else components
        if ui_targets:
            for ui_item in ui_targets[:3]:
                tid = f"TASK-{counter:02d}"
                counter += 1
                frontend_task_ids.append(tid)
                tasks.append(
                    PlanTaskItem(
                        task_id=tid,
                        task_title=f"Build Frontend View: {ui_item[:40]}",
                        description=f"Build React/TypeScript component and state management for {ui_item}.",
                        priority="medium",
                        complexity="medium",
                        dependencies=list(backend_task_ids),
                        expected_output=f"React component for {ui_item[:30]} with API client hook",
                        acceptance_criteria=[
                            f"Component {ui_item[:30]} renders cleanly with responsive layout",
                            "Data connects to corresponding backend API endpoints",
                        ],
                        verification_steps=["npm test", "npm run build"],
                    )
                )
        else:
            tid = f"TASK-{counter:02d}"
            counter += 1
            frontend_task_ids.append(tid)
            tasks.append(
                PlanTaskItem(
                    task_id=tid,
                    task_title="Build Frontend UI Views & Navigation",
                    description="Create React/TypeScript views, navigation, and API integration hooks.",
                    priority="medium",
                    complexity="large",
                    dependencies=list(backend_task_ids),
                    expected_output="React TypeScript views and routing",
                    acceptance_criteria=["Views render with responsive layout and proper error boundaries"],
                    verification_steps=["npm test", "npm run build"],
                )
            )

        # 5. QA & Automated Test Suite task
        qa_task_ids: list[str] = []
        unit_plans = qa.get("unit_testing_plan") or []
        qa_tid = f"TASK-{counter:02d}"
        counter += 1
        qa_task_ids.append(qa_tid)
        tasks.append(
            PlanTaskItem(
                task_id=qa_tid,
                task_title=f"Automated Test Suite ({', '.join(unit_plans[:2]) if unit_plans else 'Unit & Integration'})",
                description=f"Implement unit and integration test suites: {', '.join(unit_plans[:2])}. Criteria: {', '.join(qa.get('e2e_acceptance_criteria', ['All features verified'])[:2])}.",
                priority="medium",
                complexity="medium",
                dependencies=list(backend_task_ids) + list(frontend_task_ids),
                expected_output="Automated test files and verification commands",
                acceptance_criteria=[
                    "Test suite executes cleanly with zero failures",
                    "Core endpoints and UI components covered",
                ],
                verification_steps=qa.get("verification_commands", ["pytest", "npm test"])[:3],
            )
        )

        # 6. DevOps & Deployment task
        ci_stages = devops.get("ci_cd_pipeline_stages") or []
        container_spec = devops.get("container_specification") or "Docker container spec"
        devops_tid = f"TASK-{counter:02d}"
        counter += 1
        tasks.append(
            PlanTaskItem(
                task_id=devops_tid,
                task_title=f"DevOps & Sandboxed Runner ({', '.join(ci_stages[:2]) if ci_stages else container_spec[:35]})",
                description=f"Configure container specification: {container_spec[:80]} with CI pipeline stages: {', '.join(ci_stages[:3])}.",
                priority="low",
                complexity="medium",
                dependencies=list(qa_task_ids),
                expected_output="Dockerfile, docker-compose.yml, and CI/CD workflow script",
                acceptance_criteria=[
                    "Container builds cleanly without privileged permissions",
                    "CI/CD workflow stages pass validation checks",
                ],
                verification_steps=["docker build -t devforge-app .", "python manage.py check"],
            )
        )

        # Validate DAG
        is_dag_valid = validate_task_dag(tasks)
        if not is_dag_valid:
            logger.warning("Dynamic task consolidation generated an invalid DAG. Adjusting dependencies.")
            for i in range(1, len(tasks)):
                tasks[i].dependencies = [tasks[i - 1].task_id]

        exec_summary = (
            f"Project '{title}' ({domain}) was analyzed by the 10 specialist agents. "
            f"The architecture adopts {arch.get('architectural_pattern', 'Layered Modular Monolith')} with "
            f"{db_engine}. Review status: {review.get('review_status', 'Approved')}."
        )

        arch_synthesis = (
            f"Topology: {arch.get('system_topology', 'Tiered Client-Server Architecture')}\n"
            f"Recommended Stack: {', '.join(arch.get('recommended_tech_stack', []))}\n"
            f"Security Baseline: {sec.get('local_privacy_guarantees', 'Strict local isolation')}\n"
            f"Review Sign-Off: {review.get('approval_summary', 'Architectural blueprint approved for development')}"
        )

        return ConsolidatedWorkflowResult(
            workflow_id=workflow_id,
            project_title=title,
            executive_summary=exec_summary,
            architectural_synthesis=arch_synthesis,
            agent_outputs=step_outputs,
            ordered_development_tasks=tasks,
            total_estimated_complexity=scope.get("estimated_complexity", "medium"),
            ready_for_review=True,
        )
