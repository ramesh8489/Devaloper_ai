"""Unified execution manager coordinating isolated sandboxed tasks and lifecycle events."""

from __future__ import annotations

import logging
from typing import Callable

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.contracts import (
    DockerDaemonStatus,
    ExecutionRequest,
    ExecutionResult,
    RuntimeSpec,
    SandboxPolicy,
)
from ai_engine.execution.docker_client import DockerCLIAdapter
from ai_engine.execution.image_registry import SandboxImageRegistry
from ai_engine.execution.sandbox_manager import SandboxManager

logger = logging.getLogger(__name__)


class ExecutionManager:
    """Singleton-capable coordinator for all DevForge sandbox execution operations."""

    def __init__(
        self,
        docker_adapter: DockerCLIAdapter | None = None,
        image_registry: SandboxImageRegistry | None = None,
        policy: SandboxPolicy | None = None,
    ) -> None:
        self.docker = docker_adapter or DockerCLIAdapter()
        self.registry = image_registry or SandboxImageRegistry()
        self.policy = policy or SandboxPolicy()
        self.sandbox = SandboxManager(
            docker_adapter=self.docker,
            image_registry=self.registry,
            policy=self.policy,
        )

    def get_daemon_status(self, force_refresh: bool = False) -> DockerDaemonStatus:
        """Returns verified Docker Engine connectivity and platform mode."""
        return self.docker.get_status(force_refresh=force_refresh)

    def list_runtimes(self) -> list[RuntimeSpec]:
        """Returns the list of allowlisted container runtime specifications."""
        return self.registry.list_runtimes()

    def execute(
        self,
        request: ExecutionRequest,
        workspace: WorkspaceManager,
        on_log_chunk: Callable[[str, str], None] | None = None,
        policy: SandboxPolicy | None = None,
    ) -> ExecutionResult:
        """Executes the given entry file in a secure Docker sandbox container."""
        return self.sandbox.run_sandboxed(
            request=request,
            workspace=workspace,
            on_log_chunk=on_log_chunk,
            policy=policy,
        )

    def cancel(self, execution_id: str) -> bool:
        """Cancels and cleans up an in-flight execution container."""
        return self.sandbox.cancel_execution(execution_id)

    def cleanup_stale_containers(self) -> int:
        """Removes any orphaned DevForge execution containers across Docker Engine."""
        return self.docker.cleanup_stale_containers()
