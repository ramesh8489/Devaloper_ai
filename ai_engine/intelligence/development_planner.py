"""Real AI-powered Development Planning Engine.

Produces an ordered breakdown of actionable development tasks with priorities,
complexity estimates, dependency chains, acceptance criteria, and verification steps.
Does NOT execute tasks automatically.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ai_engine.intelligence.requirements_analyzer import extract_json_object
from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate


class PlanTaskItem(BaseModel):
    task_id: str = Field(description="Unique identifier e.g. TASK-01")
    task_title: str = Field(description="Actionable title for the engineering task")
    description: str = Field(description="Comprehensive technical description of implementation")
    priority: str = Field(default="medium", description="high, medium, or low")
    complexity: str = Field(default="medium", description="small, medium, or large")
    dependencies: list[str] = Field(default_factory=list, description="List of prerequisite task IDs")
    expected_output: str = Field(description="Artifacts, endpoints, or components produced")
    acceptance_criteria: list[str] = Field(default_factory=list, description="Verifiable completion criteria")
    verification_steps: list[str] = Field(default_factory=list, description="Testing or verification commands/checks")


class DevelopmentPlanDoc(BaseModel):
    plan_title: str
    summary: str
    tasks: list[PlanTaskItem] = Field(default_factory=list)


PLANNING_SYSTEM_PROMPT = """You are a Principal Engineering Lead and Technical Project Manager.
Given a software requirements specification and/or architecture document, produce an ordered, dependency-aware engineering development plan.

CRITICAL INSTRUCTIONS:
1. Respond with ONLY a single valid JSON object.
2. The JSON object MUST contain:
   - "plan_title": string
   - "summary": string
   - "tasks": list of task objects, each containing:
       - "task_id": string (e.g. "TASK-01", "TASK-02")
       - "task_title": string
       - "description": string
       - "priority": "high" | "medium" | "low"
       - "complexity": "small" | "medium" | "large"
       - "dependencies": list of prerequisite task_id strings (e.g. ["TASK-01"])
       - "expected_output": string
       - "acceptance_criteria": list of strings
       - "verification_steps": list of strings

3. Order tasks logically: data models -> backend services & APIs -> frontend UI -> integration tests -> security audit.
4. Do not invent external dependencies that do not exist.
"""


class DevelopmentPlanner:
    """Orchestrates generation of ordered engineering plans."""

    def __init__(self, router: ModelRouter, max_retries: int = 2) -> None:
        self.router = router
        self.max_retries = max_retries

    def plan(
        self,
        requirements_or_arch: dict[str, Any],
        candidates: list[RouteCandidate],
        context_prompt: str = "",
    ) -> DevelopmentPlanDoc:
        title = requirements_or_arch.get("project_title") or requirements_or_arch.get("plan_title") or "Project Plan"
        overview = requirements_or_arch.get("project_overview") or requirements_or_arch.get("system_architecture_overview") or ""

        user_content = f"Project: {title}\nOverview: {overview}\n\nTechnical Specifications:\n"
        if "functional_requirements" in requirements_or_arch:
            user_content += "Functional Requirements:\n" + "\n".join(
                f"- {f}" for f in requirements_or_arch["functional_requirements"][:10]
            )
        if "api_design" in requirements_or_arch:
            user_content += f"\nAPI Design: {requirements_or_arch['api_design'][:400]}"
        if "database_design" in requirements_or_arch:
            user_content += f"\nDatabase Design: {requirements_or_arch['database_design'][:400]}"

        if context_prompt:
            user_content += f"\n\nContext Constraints:\n{context_prompt}"

        messages = [
            ChatMessage(role="system", content=PLANNING_SYSTEM_PROMPT),
            ChatMessage(role="user", content=user_content),
        ]

        last_error = ""
        for attempt in range(self.max_retries + 1):
            if attempt > 0:
                messages.append(
                    ChatMessage(
                        role="user",
                        content=f"Your previous plan output had a JSON parsing or schema error: {last_error}. Re-output the full valid JSON object.",
                    )
                )

            req = GenerationRequest(
                model_id="",
                messages=messages,
                temperature=0.2,
                max_tokens=3500,
            )
            response = self.router.route_and_generate(req, candidates)

            try:
                raw_json = extract_json_object(response.content)
                if "tasks" not in raw_json or not isinstance(raw_json["tasks"], list):
                    raw_json["tasks"] = []
                if "plan_title" not in raw_json:
                    raw_json["plan_title"] = f"Development Plan for {title}"
                if "summary" not in raw_json:
                    raw_json["summary"] = f"Engineered implementation roadmap for {title}."

                # Sanitize individual tasks
                for idx, t in enumerate(raw_json["tasks"]):
                    if not isinstance(t, dict):
                        continue
                    t.setdefault("task_id", f"TASK-{idx + 1:02d}")
                    t.setdefault("task_title", "Implement Module Component")
                    t.setdefault("description", "Implementation details")
                    t.setdefault("priority", "medium")
                    t.setdefault("complexity", "medium")
                    t.setdefault("dependencies", [])
                    t.setdefault("expected_output", "Source code and verified unit tests")
                    t.setdefault("acceptance_criteria", ["Component executes cleanly"])
                    t.setdefault("verification_steps", ["pytest"])

                doc = DevelopmentPlanDoc.model_validate(raw_json)
                return doc
            except Exception as exc:
                last_error = str(exc)

        raise ValueError(f"Failed to generate development plan after {self.max_retries + 1} attempts: {last_error}")

