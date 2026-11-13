"""Real AI-powered Architecture Generation Engine.

Synthesizes technical architecture blueprints from verified requirements.
Separated strictly from code generation; does not modify source files.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ai_engine.intelligence.requirements_analyzer import (
    ProjectRequirementsDoc,
    extract_json_object,
)
from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate


class ProjectArchitectureDoc(BaseModel):
    """System architecture document schema."""

    system_architecture_overview: str = Field(description="High-level architecture design and topology")
    frontend_architecture: str = Field(description="Client architecture, component tree, state management")
    backend_architecture: str = Field(description="Server architecture, services, middleware, endpoints")
    ai_architecture: str = Field(description="LLM provider adapters, router, context boundary, agents")
    database_design: str = Field(description="Schema entities, relations, indexes, data integrity constraints")
    api_design: str = Field(description="REST/WebSocket endpoints, request/response contracts")
    module_structure: list[str] = Field(default_factory=list, description="Folder structure and module boundaries")
    authentication_flow: str = Field(description="Authentication, JWT token rotation, RBAC enforcement")
    security_architecture: str = Field(description="OWASP defenses, encryption at rest, path sandboxing")
    deployment_architecture: str = Field(description="Docker isolation, local desktop Tauri, cloud packaging")
    technology_stack_recommendations: list[str] = Field(default_factory=list, description="Recommended libraries/tools")
    architecture_decisions_and_explanations: list[str] = Field(default_factory=list, description="Key architectural decisions and rationale")


ARCHITECTURE_SYSTEM_PROMPT = """You are a Principal Software Architect.
Given a verified software requirements specification, generate a detailed, modular, enterprise-grade architecture blueprint.

CRITICAL INSTRUCTIONS:
1. You MUST respond with ONLY a single valid JSON object.
2. The JSON object MUST strictly contain these exact keys:
   - "system_architecture_overview": string
   - "frontend_architecture": string
   - "backend_architecture": string
   - "ai_architecture": string
   - "database_design": string
   - "api_design": string
   - "module_structure": list of strings
   - "authentication_flow": string
   - "security_architecture": string
   - "deployment_architecture": string
   - "technology_stack_recommendations": list of strings
   - "architecture_decisions_and_explanations": list of strings

3. Ensure designs emphasize zero-trust boundaries, modular layers, and clear data flows.
"""


class ArchitectureGenerator:
    """Orchestrates AI system architecture generation from requirements."""

    def __init__(self, router: ModelRouter, max_retries: int = 2) -> None:
        self.router = router
        self.max_retries = max_retries

    def generate(
        self,
        requirements: ProjectRequirementsDoc | dict[str, Any],
        candidates: list[RouteCandidate],
        context_prompt: str = "",
    ) -> ProjectArchitectureDoc:
        if isinstance(requirements, ProjectRequirementsDoc):
            req_dict = requirements.model_dump()
        else:
            req_dict = dict(requirements)

        req_summary = f"Project: {req_dict.get('project_title', 'Application')}\n"
        req_summary += f"Overview: {req_dict.get('project_overview', '')}\n"
        req_summary += f"Problem: {req_dict.get('problem_statement', '')}\n"
        req_summary += "Modules: " + ", ".join(req_dict.get("main_modules", [])) + "\n"
        req_summary += "Functional Specs:\n" + "\n".join(f"- {f}" for f in req_dict.get("functional_requirements", [])[:10])

        user_content = f"Requirements Specification:\n{req_summary}"
        if context_prompt:
            user_content += f"\n\nExisting Environment Context:\n{context_prompt}"

        messages: list[ChatMessage] = [
            ChatMessage(role="system", content=ARCHITECTURE_SYSTEM_PROMPT),
            ChatMessage(role="user", content=user_content),
        ]

        last_error = ""
        for attempt in range(self.max_retries + 1):
            if attempt > 0:
                messages.append(
                    ChatMessage(
                        role="user",
                        content=f"Your previous architecture output had a JSON parsing or schema error: {last_error}. Re-output the full valid JSON object.",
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
                for field_name in ProjectArchitectureDoc.model_fields:
                    if field_name not in raw_json:
                        if field_name in ("module_structure", "technology_stack_recommendations", "architecture_decisions_and_explanations"):
                            raw_json[field_name] = []
                        else:
                            raw_json[field_name] = f"Architecture blueprint for {field_name.replace('_', ' ')}"

                doc = ProjectArchitectureDoc.model_validate(raw_json)
                return doc
            except Exception as exc:
                last_error = str(exc)

        raise ValueError(f"Failed to generate architecture JSON after {self.max_retries + 1} attempts: {last_error}")

