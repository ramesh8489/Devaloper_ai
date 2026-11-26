"""Sandbox execution manager enforcing secure container boundaries and lifecycle isolation."""

from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Callable

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    RuntimeSpec,
    SandboxPolicy,
)
from ai_engine.execution.docker_client import DockerCLIAdapter
from ai_engine.execution.exceptions import (
    DockerUnavailableError,
    ExecutionCancelledError,
    ExecutionTimeoutError,
    HostExecutionForbiddenError,
    ImageUnavailableError,
    LinuxContainersUnsupportedError,
    RuntimeImageNotAllowedError,
    SecurityValidationError,
)
from ai_engine.execution.image_registry import SandboxImageRegistry
from ai_engine.execution.security_validator import ExecutionSecurityValidator

logger = logging.getLogger(__name__)


class SandboxManager:
    """Manages the creation, secure invocation, streaming, and cleanup of sandboxed execution containers."""

    def __init__(
        self,
        docker_adapter: DockerCLIAdapter | None = None,
        image_registry: SandboxImageRegistry | None = None,
        policy: SandboxPolicy | None = None,
    ) -> None:
        self.docker = docker_adapter or DockerCLIAdapter()
        self.registry = image_registry or SandboxImageRegistry()
        self.policy = policy or SandboxPolicy()
        self._active_containers: dict[str, str] = {}  # execution_id -> container_name

    def run_sandboxed(
        self,
        request: ExecutionRequest,
        workspace: WorkspaceManager,
        on_log_chunk: Callable[[str, str], None] | None = None,
        policy: SandboxPolicy | None = None,
    ) -> ExecutionResult:
        """
        Executes an entry file in a hardened Linux container.
        Strictly refuses host execution fallback if Docker is unavailable.
        Uses the provided per-request policy, falling back to instance default without mutating state.
        """
        effective_policy = policy or self.policy

        # Check if remote dedicated execution service is configured
        service_url = os.environ.get("EXECUTION_SERVICE_URL", "").rstrip("/")
        if service_url:
            # When execution service is configured, delegate execution over authenticated internal endpoint
            token = os.environ.get("EXECUTION_SERVICE_TOKEN") or os.environ.get("DEVFORGE_ENCRYPTION_KEY") or ""
            headers = {"X-DevForge-Execution-Token": token, "Content-Type": "application/json"}
            payload = {
                "request": request.model_dump(),
                "policy": effective_policy.model_dump(),
            }
            try:
                import httpx
                timeout_val = float((request.timeout_seconds or effective_policy.timeout_seconds) + 15)
                resp = httpx.post(
                    f"{service_url}/execute",
                    headers=headers,
                    json=payload,
                    timeout=timeout_val,
                )
                if resp.status_code == 200:
                    res = ExecutionResult(**resp.json())
                    if on_log_chunk and res.stdout:
                        on_log_chunk("stdout", res.stdout)
                    if on_log_chunk and res.stderr:
                        on_log_chunk("stderr", res.stderr)
                    return res
                elif resp.status_code == 403:
                    raise SecurityValidationError(f"Execution rejected by security policy: {resp.text}")
                elif resp.status_code == 503:
                    raise DockerUnavailableError(f"Docker engine unavailable on execution service: {resp.text}")
                else:
                    return ExecutionResult(
                        execution_id=request.execution_id,
                        status=ExecutionStatus.FAILED,
                        exit_code=-1,
                        stdout="",
                        stderr=f"Execution service error (HTTP {resp.status_code}): {resp.text[:200]}",
                        duration_ms=0,
                        is_timeout=False,
                        container_id="",
                        error_message=f"Execution service error: HTTP {resp.status_code}",
                    )
            except (DockerUnavailableError, SecurityValidationError, LinuxContainersUnsupportedError):
                raise
            except Exception as exc:
                raise DockerUnavailableError(f"Failed to communicate with execution service at {service_url}: {exc}")

        # CRITICAL SAFETY: Verify Docker availability and Linux engine
        daemon_status = self.docker.ensure_ready()
        if not daemon_status.is_available:
            raise DockerUnavailableError("Docker is offline. Host execution fallback is strictly prohibited.")
        if not daemon_status.is_linux:
            raise LinuxContainersUnsupportedError("Docker daemon is not operating in Linux container mode.")

        # 1. Resolve and validate runtime
        runtime_spec: RuntimeSpec = self.registry.get_runtime(request.runtime)

        # 2. Check that image is available locally or pull it
        if not self.docker.is_image_available(runtime_spec.image):
            logger.info("Image %s not in local cache; pulling...", runtime_spec.image)
            pulled = self.docker.pull_image(runtime_spec.image)
            if not pulled:
                raise ImageUnavailableError(f"Container runtime image '{runtime_spec.image}' could not be loaded.")

        # 3. Assemble command vector: either custom test command or entry file
        if request.custom_command:
            validated_cmd = ExecutionSecurityValidator.validate_command_args(request.custom_command)
            if not validated_cmd:
                raise SecurityValidationError("Custom command array cannot be empty.")
            binary = validated_cmd[0].lower()
            allowed_binaries = {"pytest", "python", "python3", "unittest", "node", "npm", "npx", "vitest", "jest"}
            if binary not in allowed_binaries:
                raise SecurityValidationError(f"Binary '{binary}' is not an authorized test runner. Allowed: {allowed_binaries}")
            # Ensure no path traversal in tokens
            for token in validated_cmd:
                if ".." in token or token.startswith("/"):
                    raise SecurityValidationError(f"Path traversal or absolute path forbidden in command: '{token}'")
            container_cmd = validated_cmd
        else:
            # Validate entry file against workspace security
            validated_entry = ExecutionSecurityValidator.validate_entry_file(
                workspace=workspace,
                runtime_spec=runtime_spec,
                entry_file=request.entry_file,
            )
            validated_args = ExecutionSecurityValidator.validate_command_args(request.command_args)
            container_cmd = list(runtime_spec.default_command_prefix)
            container_cmd.append(validated_entry)
            container_cmd.extend(validated_args)

        # 4. Assemble container execution arguments
        timeout_seconds = request.timeout_seconds or effective_policy.timeout_seconds
        container_name = f"devforge-exec-{request.execution_id[:16]}"
        self._active_containers[request.execution_id] = container_name

        workspace_root = Path(workspace.project_root).resolve()
        # Convert path to posix format for docker volume mount on Windows
        posix_workspace = str(workspace_root).replace("\\", "/")

        docker_args = [
            "docker", "run",
            "--name", container_name,
            "--label", "devforge.execution=true",
            "--label", f"devforge.execution_id={request.execution_id}",
            "--label", f"devforge.project_id={request.project_id}",
        ]

        if getattr(effective_policy, "no_new_privileges", True):
            docker_args.append("--security-opt=no-new-privileges:true")

        if effective_policy.cap_drop_all:
            docker_args.append("--cap-drop=ALL")

        if effective_policy.network_disabled:
            docker_args.append("--network=none")

        if effective_policy.read_only_root:
            docker_args.append("--read-only")

        if effective_policy.user:
            docker_args.extend(["--user", effective_policy.user])

        # Resource limits
        docker_args.extend([
            f"--memory={effective_policy.memory_limit_mb}m",
            f"--cpus={effective_policy.cpu_quota}",
            f"--pids-limit={effective_policy.pids_limit}",
        ])

        # Writable memory-backed /tmp for python/node execution
        docker_args.append(f"--tmpfs=/tmp:rw,noexec,nosuid,size={effective_policy.tmpfs_size_mb}m")

        # Mount workspace read-only
        docker_args.extend([
            "-v", f"{posix_workspace}:/workspace:ro",
            "-w", "/workspace",
        ])

        # Target image and command
        docker_args.append(runtime_spec.image)
        docker_args.extend(container_cmd)

        start_time = time.time()
        stdout_chunks: list[bytes] = []
        stderr_chunks: list[bytes] = []
        stdout_len = 0
        stderr_len = 0
        is_timeout = False
        is_cancelled = False
        exit_code: int | None = None

        proc = None
        try:
            logger.info("Executing container %s for execution %s", container_name, request.execution_id)
            proc = subprocess.Popen(
                docker_args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
            )

            try:
                raw_stdout, raw_stderr = proc.communicate(timeout=float(timeout_seconds))
                exit_code = proc.returncode
            except subprocess.TimeoutExpired:
                is_timeout = True
                logger.warning("Execution %s timed out after %s seconds", request.execution_id, timeout_seconds)
                self.docker.stop_container(container_name, timeout_seconds=1)
                try:
                    raw_stdout, raw_stderr = proc.communicate(timeout=2.0)
                except Exception:
                    proc.kill()
                    raw_stdout, raw_stderr = b"", b"Execution timed out."

            # Process output streams with strict byte caps
            max_bytes = effective_policy.max_output_bytes
            stdout_str = raw_stdout.decode("utf-8", errors="replace")
            if len(stdout_str.encode("utf-8")) > max_bytes:
                stdout_str = stdout_str[:max_bytes] + "\n... [DevForge Sandbox: Output truncated at limit]"

            stderr_str = raw_stderr.decode("utf-8", errors="replace")
            if len(stderr_str.encode("utf-8")) > max_bytes:
                stderr_str = stderr_str[:max_bytes] + "\n... [DevForge Sandbox: Error output truncated at limit]"

            if on_log_chunk and stdout_str:
                on_log_chunk("stdout", stdout_str)
            if on_log_chunk and stderr_str:
                on_log_chunk("stderr", stderr_str)

        except Exception as exc:
            logger.error("Error during containerized execution %s: %s", request.execution_id, exc)
            return ExecutionResult(
                execution_id=request.execution_id,
                status=ExecutionStatus.FAILED,
                exit_code=-1,
                stdout="",
                stderr=str(exc),
                duration_ms=int((time.time() - start_time) * 1000),
                is_timeout=False,
                container_id=container_name,
                error_message=f"Container execution failure: {exc}",
            )
        finally:
            # Always cleanly remove container
            self._active_containers.pop(request.execution_id, None)
            self.docker.remove_container(container_name, force=True)

        duration_ms = int((time.time() - start_time) * 1000)

        # Determine status
        if is_timeout:
            status = ExecutionStatus.TIMEOUT
            error_msg = f"Execution exceeded maximum timeout of {timeout_seconds} seconds."
        elif exit_code == 0:
            status = ExecutionStatus.COMPLETED
            error_msg = ""
        else:
            status = ExecutionStatus.FAILED
            error_msg = f"Process terminated with non-zero exit code: {exit_code}"

        return ExecutionResult(
            execution_id=request.execution_id,
            status=status,
            exit_code=exit_code,
            stdout=stdout_str,
            stderr=stderr_str,
            duration_ms=duration_ms,
            is_timeout=is_timeout,
            container_id=container_name,
            error_message=error_msg,
        )

    def cancel_execution(self, execution_id: str) -> bool:
        """Immediately stops and removes an actively running container for the execution."""
        service_url = os.environ.get("EXECUTION_SERVICE_URL", "").rstrip("/")
        if service_url:
            token = os.environ.get("EXECUTION_SERVICE_TOKEN") or os.environ.get("DEVFORGE_ENCRYPTION_KEY") or ""
            headers = {"X-DevForge-Execution-Token": token, "Content-Type": "application/json"}
            try:
                import httpx
                resp = httpx.post(
                    f"{service_url}/cancel",
                    headers=headers,
                    json={"execution_id": execution_id},
                    timeout=10.0,
                )
                if resp.status_code == 200:
                    return bool(resp.json().get("cancelled", False))
                return False
            except Exception as exc:
                logger.warning("Failed to cancel via execution service: %s", exc)
                return False

        container_name = self._active_containers.get(execution_id)
        if not container_name:
            # Fallback to search labeled containers
            target = f"devforge-exec-{execution_id[:16]}"
            return self.docker.remove_container(target, force=True)

        logger.info("Cancelling execution container %s for execution %s", container_name, execution_id)
        self.docker.stop_container(container_name, timeout_seconds=1)
        removed = self.docker.remove_container(container_name, force=True)
        self._active_containers.pop(execution_id, None)
        return removed
