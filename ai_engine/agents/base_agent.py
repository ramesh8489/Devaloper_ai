"""Base agent interface and contracts for DevForge AI multi-agent system."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
import json
import logging
import time
from typing import Any, Callable

from pydantic import BaseModel, Field

from ai_engine.intelligence.requirements_analyzer import extract_json_object
from ai_engine.providers.base import (
    AIExecutionMode,
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate

logger = logging.getLogger("devforge.agents")


class AgentTaskStatus(str, Enum):
    IDLE = "idle"
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    NOT_IMPLEMENTED = "not_implemented_phase_3"


class AgentPermissionConfig(BaseModel):
    can_read_files: bool = True
    can_write_files: bool = False
    can_propose_commands: bool = False
    can_execute_commands: bool = False
    can_access_network: bool = False
    requires_human_approval_for_writes: bool = True


class AgentDefinition(BaseModel):
    agent_id: str
    name: str
    role: str
    description: str
    allowed_tools: list[str]
    permissions: AgentPermissionConfig
    status: AgentTaskStatus = AgentTaskStatus.IDLE
    execution_metadata: dict[str, Any] = Field(default_factory=dict)


class AgentTaskSpec(BaseModel):
    task_id: str
    project_id: str
    agent_id: str
    title: str
    instructions: str
    input_context: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AgentTaskResult(BaseModel):
    task_id: str
    agent_id: str
    status: AgentTaskStatus
    summary: str
    artifacts: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class BaseAgent(ABC):
    """Independent agent interface decoupled from Django HTTP views."""

    definition: AgentDefinition
    schema_cls: type[BaseModel] | None = None

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router

    def describe(self) -> AgentDefinition:
        return self.definition

    def prepare_task(self, spec: AgentTaskSpec) -> AgentTaskResult:
        """Validate and prepare a project development task assigned to this agent."""
        return AgentTaskResult(
            task_id=spec.task_id,
            agent_id=self.definition.agent_id,
            status=AgentTaskStatus.QUEUED,
            summary=f"Task '{spec.title}' verified and queued for {self.definition.name}.",
            artifacts=[],
            metadata={
                "role": self.definition.role,
                "allowed_tools": self.definition.allowed_tools,
                "priority": spec.input_context.get("priority", "medium"),
            },
        )

    def build_step_prompt(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
    ) -> tuple[str, str]:
        """Construct role-specific system prompt and user prompt."""
        raise NotImplementedError

    def execute_orchestration_step(
        self,
        project_idea: str,
        upstream_outputs: dict[str, Any],
        candidates: list[RouteCandidate],
        execution_mode: AIExecutionMode = AIExecutionMode.LOCAL_ONLY,
        preferred_model_id: str | None = None,
        is_cancelled: Callable[[], bool] | None = None,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        """Execute the agent step with strict schema validation and bounded retries."""
        if not self.router:
            raise RuntimeError(f"Agent {self.definition.name} has no ModelRouter configured.")

        if self.schema_cls is None:
            raise RuntimeError(f"Agent {self.definition.name} has no schema_cls defined.")

        if is_cancelled and is_cancelled():
            raise InterruptedError("Workflow was cancelled by user.")

        system_prompt, base_user_prompt = self.build_step_prompt(project_idea, upstream_outputs)
        start_time = time.time()
        last_error = ""

        # Retries: initial attempt + up to max_retries on validation / parsing error
        for attempt in range(max_retries + 1):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Workflow was cancelled by user.")

            prompt_text = base_user_prompt
            if attempt > 0:
                prompt_text += (
                    f"\n\nPREVIOUS ATTEMPT FAILED WITH ERROR:\n{last_error}\n\n"
                    "Please correct the output. Respond with ONLY a valid, parseable JSON object matching the required schema. "
                    "Ensure all required fields are included."
                )

            request = GenerationRequest(
                model_id=preferred_model_id or "default",
                messages=[
                    ChatMessage(role="system", content=system_prompt),
                    ChatMessage(role="user", content=prompt_text),
                ],
                temperature=0.2,
                max_tokens=1500,
                contains_private_code=False,
                cloud_consent_granted=(execution_mode != AIExecutionMode.LOCAL_ONLY),
            )

            try:
                response = self.router.route_and_generate(
                    request=request,
                    candidates=candidates,
                    mode=execution_mode,
                    is_cancelled=is_cancelled,
                )
                raw_text = response.content.strip()
                parsed = extract_json_object(raw_text)

                # Strict Pydantic validation (NO placeholder injection!)
                validated = self.schema_cls(**parsed)
                duration = time.time() - start_time

                return {
                    "agent_id": self.definition.agent_id,
                    "agent_role": self.definition.role,
                    "status": "completed",
                    "output_data": validated.model_dump(),
                    "raw_output": raw_text[:2000],
                    "duration_seconds": round(duration, 2),
                    "retry_count": attempt,
                    "error_details": "",
                    "provider_used": response.provider_id,
                    "model_used": response.model_id,
                }
            except InterruptedError:
                raise
            except Exception as exc:
                last_error = str(exc)
                logger.warning(
                    "Agent %s (role %s) attempt %d failed: %s",
                    self.definition.agent_id,
                    self.definition.role,
                    attempt,
                    last_error,
                )
                if attempt >= max_retries:
                    duration = time.time() - start_time
                    return {
                        "agent_id": self.definition.agent_id,
                        "agent_role": self.definition.role,
                        "status": "failed",
                        "output_data": {},
                        "raw_output": "",
                        "duration_seconds": round(duration, 2),
                        "retry_count": attempt,
                        "error_details": f"Validation failed after {max_retries} retries: {last_error}",
                        "provider_used": "",
                        "model_used": "",
                    }

        return {
            "agent_id": self.definition.agent_id,
            "agent_role": self.definition.role,
            "status": "failed",
            "output_data": {},
            "raw_output": "",
            "duration_seconds": 0.0,
            "retry_count": max_retries,
            "error_details": last_error or "Exhausted retries",
            "provider_used": "",
            "model_used": "",
        }

