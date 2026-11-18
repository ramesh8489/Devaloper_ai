"""Workspace & path-safety service helpers and isolated execution coordinators."""

from __future__ import annotations

import logging
import posixpath
from pathlib import Path, PurePosixPath
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution import (
    DockerAvailabilityChecker,
    DockerCLIAdapter,
    ExecutionManager,
    ExecutionRequest,
    ExecutionStatus,
    RuntimeSpec,
    SandboxPolicy,
)
from ai_engine.workspace.interfaces import DockerExecutionSpec
from apps.audit.services import log_audit_event
from apps.workspace.models import Execution

logger = logging.getLogger(__name__)

# Reusable execution manager instance
_execution_manager: ExecutionManager | None = None


def get_execution_manager() -> ExecutionManager:
    global _execution_manager
    if _execution_manager is None:
        _execution_manager = ExecutionManager()
    return _execution_manager


def sanitize_workspace_relative_path(raw_path: str) -> str:
    if not raw_path or "\x00" in raw_path:
        raise ValidationError({"path": "Invalid file path."})

    normalized_slashes = raw_path.replace("\\", "/").strip()
    if normalized_slashes.startswith("/") or (len(normalized_slashes) >= 2 and normalized_slashes[1] == ":"):
        raise ValidationError({"path": "Absolute paths are forbidden in workspace files."})

    pure = PurePosixPath(posixpath.normpath(normalized_slashes))
    if pure.parts and pure.parts[0] in ("..", "."):
        raise ValidationError({"path": "Path traversal outside project workspace is forbidden."})
    if ".." in pure.parts:
        raise ValidationError({"path": "Path traversal ('..') is forbidden."})
    cleaned = pure.as_posix()
    if cleaned in ("", "."):
        raise ValidationError({"path": "File path cannot be empty."})
    return cleaned


def build_phase1_docker_policy(project) -> dict:
    config = getattr(project, "configuration", None)
    spec = DockerExecutionSpec(
        image="python:3.13-slim",
        command=["echo", "Docker execution activates in Phase 3/4"],
        workspace_mount_path=str(Path("/workspace") / str(project.id)),
        memory_limit_mb=config.docker_memory_mb if config else 512,
        cpu_quota_cores=config.docker_cpu_limit if config else 1.0,
    )
    return {
        "mode": project.workspace_mode,
        "execution_environment": config.execution_environment if config else "docker_isolated",
        "sandbox_policy": {
            "privileged": spec.privileged,
            "network_disabled": spec.network_disabled,
            "read_only_root_fs": spec.read_only_root_fs,
            "memory_limit_mb": spec.memory_limit_mb,
            "cpu_quota_cores": spec.cpu_quota_cores,
            "timeout_seconds": spec.timeout_seconds,
            "requires_user_approval": spec.requires_user_approval,
        },
    }


def get_docker_status(force_refresh: bool = False) -> dict:
    """Queries Docker Engine health and returns serializable status."""
    manager = get_execution_manager()
    status = manager.get_daemon_status(force_refresh=force_refresh)
    return {
        "is_available": status.is_available,
        "server_version": status.server_version,
        "api_version": status.api_version,
        "os_type": status.os_type,
        "is_linux": status.is_linux,
        "containers_running": status.containers_running,
        "images_count": status.images_count,
        "error_detail": status.error_detail,
    }


def list_execution_runtimes() -> list[dict]:
    """Returns allowlisted execution runtimes."""
    manager = get_execution_manager()
    return [
        {
            "id": r.id,
            "display_name": r.display_name,
            "image": r.image,
            "default_command_prefix": r.default_command_prefix,
            "allowed_extensions": r.allowed_extensions,
            "description": r.description,
        }
        for r in manager.list_runtimes()
    ]


def trigger_sandboxed_execution(
    project,
    user,
    runtime: str,
    entry_file: str,
    command_args: list[str] | None = None,
    timeout_seconds: int = 30,
    request=None,
) -> Execution:
    """
    Validates environment and executes target file in an isolated Docker container.
    Host fallback is strictly prohibited.
    """
    # Verify ownership before execution
    if project.owner_id != getattr(user, "id", None):
        raise PermissionDenied("You do not have permission to execute code in this workspace.")

    manager = get_execution_manager()
    status = manager.get_daemon_status()
    if not status.is_available:
        raise ValidationError(
            {"docker": f"Docker daemon is not available: {status.error_detail}. Cannot execute code."}
        )
    if not status.is_linux:
        raise ValidationError(
            {"docker": f"Docker is running in '{status.os_type}' mode. DevForge AI strictly requires Linux containers."}
        )

    # Clean relative entry file path
    clean_entry = sanitize_workspace_relative_path(entry_file)
    command_str = f"{runtime} {clean_entry}"
    if command_args:
        command_str += f" {' '.join(str(a) for a in command_args)}"

    # Determine resource limits from project config or defaults
    config = getattr(project, "configuration", None)
    memory_mb = getattr(config, "docker_memory_mb", 256) if config else 256
    cpu_limit = float(getattr(config, "docker_cpu_limit", 0.5)) if config else 0.5

    policy = SandboxPolicy(
        memory_limit_mb=max(64, min(memory_mb, 1024)),
        cpu_quota=max(0.1, min(cpu_limit, 2.0)),
        timeout_seconds=max(1, min(timeout_seconds, 180)),
    )

    # Create initial Execution record
    now = timezone.now()
    execution = Execution.objects.create(
        project=project,
        triggered_by=user,
        environment=Execution.Environment.DOCKER,
        runtime=runtime,
        entry_file=clean_entry,
        command=command_str[:500],
        status=Execution.Status.RUNNING,
        resource_limits={
            "memory_limit_mb": policy.memory_limit_mb,
            "cpu_quota": policy.cpu_quota,
            "timeout_seconds": policy.timeout_seconds,
            "pids_limit": policy.pids_limit,
            "network_disabled": policy.network_disabled,
            "read_only_root": policy.read_only_root,
            "user": policy.user,
        },
        started_at=now,
    )

    log_audit_event(
        action="execution.started",
        resource_type="Execution",
        resource_id=str(execution.id),
        actor=user,
        request=request,
        details={
            "project_id": str(project.id),
            "runtime": runtime,
            "entry_file": clean_entry,
        },
    )

    workspace = WorkspaceManager(str(project.id))
    exec_req = ExecutionRequest(
        execution_id=str(execution.id),
        project_id=str(project.id),
        runtime=runtime,
        entry_file=clean_entry,
        command_args=command_args or [],
        timeout_seconds=policy.timeout_seconds,
    )

    try:
        res = manager.execute(exec_req, workspace=workspace, policy=policy)

        execution.exit_code = res.exit_code
        execution.stdout = res.stdout
        execution.stderr = res.stderr
        execution.duration_ms = res.duration_ms
        execution.is_timeout = res.is_timeout
        execution.container_id = res.container_id
        execution.error_message = res.error_message
        execution.completed_at = timezone.now()

        if res.status == ExecutionStatus.COMPLETED:
            execution.status = Execution.Status.SUCCEEDED
        elif res.status == ExecutionStatus.TIMEOUT:
            execution.status = Execution.Status.TIMEOUT
        elif res.status == ExecutionStatus.CANCELLED:
            execution.status = Execution.Status.CANCELLED
        else:
            execution.status = Execution.Status.FAILED

        execution.save()

        log_audit_event(
            action="execution.completed",
            resource_type="Execution",
            resource_id=str(execution.id),
            actor=user,
            request=request,
            details={
                "project_id": str(project.id),
                "status": execution.status,
                "exit_code": execution.exit_code,
                "duration_ms": execution.duration_ms,
            },
        )
        return execution

    except Exception as exc:
        logger.error("Execution failed for %s: %s", execution.id, exc)
        execution.status = Execution.Status.FAILED
        execution.error_message = str(exc)
        execution.completed_at = timezone.now()
        execution.save()
        raise


def cancel_sandboxed_execution(execution: Execution, user, request=None) -> bool:
    """Cancels a running execution container."""
    manager = get_execution_manager()
    success = manager.cancel(str(execution.id))
    execution.status = Execution.Status.CANCELLED
    execution.completed_at = timezone.now()
    execution.error_message = "Execution cancelled by user."
    execution.save()

    log_audit_event(
        action="execution.cancelled",
        resource_type="Execution",
        resource_id=str(execution.id),
        actor=user,
        request=request,
        details={"project_id": str(execution.project.id)},
    )
    return success


def cleanup_stale_containers() -> int:
    """Cleans up orphan execution containers."""
    manager = get_execution_manager()
    return manager.cleanup_stale_containers()
