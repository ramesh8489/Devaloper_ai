"""Real AI-powered Requirements Analysis Engine.

Transforms a user's natural-language idea into a validated 17-field structured
specification. Includes JSON extraction, schema validation, and bounded correction.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate


class ProjectRequirementsDoc(BaseModel):
    """Structured requirements document validated against Phase 2 specifications."""

    project_title: str = Field(description="Name or working title for the software project")
    project_overview: str = Field(description="High level summary of what the software does")
    problem_statement: str = Field(description="Core problem or pain point being solved")
    objectives: list[str] = Field(default_factory=list, description="Measurable goals")
    target_users: list[str] = Field(default_factory=list, description="Primary user personas")
    user_roles: list[str] = Field(default_factory=list, description="RBAC and user roles")
    functional_requirements: list[str] = Field(default_factory=list, description="Core feature specs")
    non_functional_requirements: list[str] = Field(default_factory=list, description="Performance, reliability, security specs")
    main_modules: list[str] = Field(default_factory=list, description="High-level modules/subsystems")
    frontend_requirements: list[str] = Field(default_factory=list, description="UI/UX & client requirements")
    backend_requirements: list[str] = Field(default_factory=list, description="API & server requirements")
    database_requirements: list[str] = Field(default_factory=list, description="Data storage & schema requirements")
    authentication_and_authorization: list[str] = Field(default_factory=list, description="Auth, JWT, RBAC requirements")
    security_requirements: list[str] = Field(default_factory=list, description="Encryption, validation, boundary checks")
    external_integrations: list[str] = Field(default_factory=list, description="External APIs or third party services")
    constraints: list[str] = Field(default_factory=list, description="Technical, budget, or environment constraints")
    assumptions: list[str] = Field(default_factory=list, description="Identified domain and technical assumptions")
    open_questions: list[str] = Field(default_factory=list, description="Unresolved questions for user clarification")


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from raw LLM output."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise ValueError("LLM returned empty output.")

    # 1. Look for ```json ... ``` blocks
    code_block = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if code_block:
        candidate = code_block.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    # 2. Look for outermost balanced { ... }
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        candidate = cleaned[first_brace : last_brace + 1].strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            # Simple heuristic repair: remove trailing commas before closing braces/brackets
            repaired = re.sub(r",\s*([\}\]])", r"\1", candidate)
            return json.loads(repaired)

    # 3. Direct parse attempt
    return json.loads(cleaned)


REQUIREMENTS_SYSTEM_PROMPT = """You are a Principal Software Architect and Requirements Engineer.
Analyze the user's software idea and produce a comprehensive, structured technical specification.

CRITICAL INSTRUCTIONS:
1. You MUST respond with ONLY a single valid JSON object. Do not wrap in markdown prose or conversational text.
2. The JSON object MUST strictly contain these exact keys:
   - "project_title": string
   - "project_overview": string
   - "problem_statement": string
   - "objectives": list of strings
   - "target_users": list of strings
   - "user_roles": list of strings
   - "functional_requirements": list of strings
   - "non_functional_requirements": list of strings
   - "main_modules": list of strings
   - "frontend_requirements": list of strings
   - "backend_requirements": list of strings
   - "database_requirements": list of strings
   - "authentication_and_authorization": list of strings
   - "security_requirements": list of strings
   - "external_integrations": list of strings
   - "constraints": list of strings
   - "assumptions": list of strings (Do not invent missing specs without identifying them as assumptions!)
   - "open_questions": list of strings (Unresolved design ambiguities)

3. Be specific, professional, and practical for full-stack software development.
"""


class RequirementsAnalyzer:
    """Orchestrates AI requirements extraction with bounded correction/retry."""

    def __init__(self, router: ModelRouter, max_retries: int = 2) -> None:
        self.router = router
        self.max_retries = max_retries

    def analyze(
        self,
        idea: str,
        candidates: list[RouteCandidate],
        context_prompt: str = "",
    ) -> ProjectRequirementsDoc:
        if not idea.strip():
            raise ValueError("Project idea cannot be empty.")

        user_content = f"Project Idea:\n{idea.strip()}"
        if context_prompt:
            user_content += f"\n\nExisting Context:\n{context_prompt}"

        messages: list[ChatMessage] = [
            ChatMessage(role="system", content=REQUIREMENTS_SYSTEM_PROMPT),
            ChatMessage(role="user", content=user_content),
        ]

        last_error = ""
        for attempt in range(self.max_retries + 1):
            if attempt > 0:
                messages.append(
                    ChatMessage(
                        role="user",
                        content=(
                            f"Your previous response had a JSON parsing or schema error: {last_error}\n"
                            "Please re-output the COMPLETE valid JSON object with all required keys."
                        ),
                    )
                )

            req = GenerationRequest(
                model_id="",
                messages=messages,
                temperature=0.2,
                max_tokens=3000,
            )
            response = self.router.route_and_generate(req, candidates)

            try:
                raw_json = extract_json_object(response.content)
                # Coerce missing lists into empty lists to tolerate small 1.5b model variance
                for field_name in ProjectRequirementsDoc.model_fields:
                    if field_name not in raw_json:
                        if field_name.startswith("project_") or field_name == "problem_statement":
                            raw_json[field_name] = f"Specification for {idea[:60]}"
                        else:
                            raw_json[field_name] = []
                    elif isinstance(raw_json[field_name], str) and field_name not in (
                        "project_title",
                        "project_overview",
                        "problem_statement",
                    ):
                        raw_json[field_name] = [raw_json[field_name]]

                doc = ProjectRequirementsDoc.model_validate(raw_json)
                return doc
            except Exception as exc:
                last_error = str(exc)

        raise ValueError(
            f"Failed to produce valid requirements JSON after {self.max_retries + 1} attempts. Last error: {last_error}"
        )

