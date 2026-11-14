"""Contracts, schemas, and policies for Phase 5 Secure Docker Container Execution."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class ExecutionStatus(str, Enum):
    QUEUED = "queued"
    PREPARING = "preparing"
    STARTING = "starting"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


class RuntimeSpec(BaseModel):
    """Specification for an approved runtime image in the allowlisted registry."""

    id: str = Field(..., description="Unique runtime identifier (e.g. 'python3', 'node20').")
    display_name: str = Field(..., description="Human readable name.")
    image: str = Field(..., description="Exact allowlisted Docker image tag.")
    default_command_prefix: list[str] = Field(
        default_factory=list,
        description="Command array prefix used to invoke entry files (e.g. ['python', '-u']).",
    )
    allowed_extensions: list[str] = Field(
        default_factory=list,
        description="Allowed file extensions for entry points (e.g. ['.py']).",
    )
    version_command: list[str] = Field(
        default_factory=list,
        description="Harmless command to check runtime version in container.",
    )
    description: str = Field(default="", description="Runtime description and usage details.")


class SandboxPolicy(BaseModel):
    """Hardened security limits applied to execution containers."""

    memory_limit_mb: int = Field(default=256, ge=64, le=1024, description="RAM limit in MB.")
    cpu_quota: float = Field(default=0.5, ge=0.1, le=2.0, description="CPU core quota.")
    pids_limit: int = Field(default=64, ge=16, le=256, description="Maximum simultaneous processes.")
    timeout_seconds: int = Field(default=30, ge=1, le=180, description="Max execution time in seconds.")
    read_only_root: bool = Field(default=True, description="Enforce read-only root filesystem.")
    network_disabled: bool = Field(default=True, description="Disable all container networking.")
    cap_drop_all: bool = Field(default=True, description="Drop all Linux capabilities.")
    no_new_privileges: bool = Field(default=True, description="Prevent privilege escalation.")
    user: str = Field(default="65534:65534", description="Execute as non-root user (nobody).")
    tmpfs_size_mb: int = Field(default=64, description="Size of writable memory-backed /tmp.")
    max_output_bytes: int = Field(default=512 * 1024, description="Max stdout/stderr bytes captured (512 KB).")


class ExecutionRequest(BaseModel):
    """Request payload to initiate a sandboxed execution."""

    execution_id: str
    project_id: str
    runtime: str = "python3"
    entry_file: str = ""
    command_args: list[str] = Field(default_factory=list)
    custom_command: list[str] = Field(default_factory=list, description="Explicit test command array, e.g. ['pytest', '-v']")
    timeout_seconds: int | None = None


class ExecutionResult(BaseModel):
    """Outcome and captured logs of a containerized execution."""

    execution_id: str
    status: ExecutionStatus
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    is_timeout: bool = False
    container_id: str = ""
    error_message: str = ""


class DockerDaemonStatus(BaseModel):
    """Status information regarding Docker Engine connectivity and platform."""

    is_available: bool
    server_version: str = ""
    api_version: str = ""
    os_type: str = ""
    is_linux: bool = True
    containers_running: int = 0
    images_count: int = 0
    error_detail: str = ""
