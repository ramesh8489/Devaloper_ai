"""Workspace & path-safety service helpers."""

from __future__ import annotations

import posixpath
from pathlib import Path, PurePosixPath

from rest_framework.exceptions import ValidationError

from ai_engine.workspace.interfaces import DockerExecutionSpec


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

