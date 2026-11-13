"""Base agent interface and contracts for DevForge AI multi-agent system."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from ai_engine.router.model_router import ModelRouter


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

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router

    def describe(self) -> AgentDefinition:
        return self.definition

    @abstractmethod
    def prepare_task(self, spec: AgentTaskSpec) -> AgentTaskResult:
        """Validate task inputs & permissions. Autonomous execution activates in Phase 3."""

