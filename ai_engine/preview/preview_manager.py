"""Docker-isolated application preview manager for DevForge AI Phase 7."""

from __future__ import annotations

import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ai_engine.browser.exceptions import (
    PreviewEngineError,
    PreviewHealthcheckError,
    PreviewLaunchError,
)
from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.docker_client import DockerCLIAdapter
from ai_engine.execution.image_registry import SandboxImageRegistry
from ai_engine.preview.detector import AppDetector, AppLaunchSpec
from ai_engine.preview.port_manager import LOOPBACK_HOST, PortManager

logger = logging.getLogger(__name__)


@dataclass
class PreviewLaunchResult:
    session_id: str
    container_id: str
    container_name: str
    host_port: int
    container_port: int
    preview_url: str
    runtime: str
    entry_command: list[str]
    is_healthy: bool
    status: str
    error_message: str = ""


class PreviewManager:
    """Manages the lifecycle of isolated web application preview containers."""

    def __init__(
        self,
        docker_adapter: DockerCLIAdapter | None = None,
        image_registry: SandboxImageRegistry | None = None,
    ) -> None:
        self.adapter = docker_adapter or DockerCLIAdapter()
        self.registry = image_registry or SandboxImageRegistry()

    def _ensure_preview_network(self, network_name: str) -> None:
        """Ensures dedicated isolated preview network exists on Docker Engine."""
        try:
            check_proc = subprocess.run(
                ["docker", "network", "inspect", network_name],
                capture_output=True,
                text=True,
                timeout=4.0,
                shell=False,
            )
            if check_proc.returncode != 0:
                subprocess.run(
                    ["docker", "network", "create", "--driver", "bridge", "--label", "devforge.network=preview", network_name],
                    capture_output=True,
                    text=True,
                    timeout=5.0,
                    shell=False,
                )
        except Exception as exc:
            logger.warning("Could not verify or create preview network %s: %s", network_name, exc)

    def launch_preview(
        self,
        session_id: str,
        project_id: str,
        workspace: WorkspaceManager,
        custom_entry_file: str = "",
        custom_command: list[str] | None = None,
        custom_port: int | None = None,
        preferred_host_port: int | None = None,
        memory_limit_mb: int = 384,
        cpu_quota: float = 0.5,
        healthcheck_timeout: float = 8.0,
        user_id: str = "",
    ) -> PreviewLaunchResult:
        """
        Launches an application inside a hardened, isolated Docker sandbox container.
        Binds port strictly to 127.0.0.1 (local loopback) to prevent unauthorized network exposure.
        Enforces dedicated preview network and null-routes all cloud metadata and internal service DNS.
        """
        # 1. Verify Docker availability and Linux containers
        self.adapter.ensure_ready()

        # 2. Detect launch specification (runtime, entry command, container port)
        launch_spec: AppLaunchSpec = AppDetector.detect_launch_spec(
            workspace=workspace,
            custom_entry_file=custom_entry_file,
            custom_command=custom_command,
            custom_container_port=custom_port,
        )

        runtime_spec = self.registry.get_runtime(launch_spec.runtime)
        image_tag = runtime_spec.image

        # 3. Allocate safe loopback port
        host_port = PortManager.allocate_port(preferred_port=preferred_host_port)
        preview_url = f"http://{LOOPBACK_HOST}:{host_port}"

        # Clean identifiers and assemble isolated, non-colliding container name
        clean_session = re.sub(r"[^a-zA-Z0-9_-]", "", session_id)
        clean_project = re.sub(r"[^a-zA-Z0-9_-]", "", project_id)
        clean_user = re.sub(r"[^a-zA-Z0-9_-]", "", user_id)
        if clean_user:
            container_name = f"devforge-preview-{clean_user[:8]}-{clean_project[:8]}-{clean_session[:16]}"
        else:
            container_name = f"devforge-preview-{clean_session}"

        # Clean up any existing container with same name
        self.adapter.remove_container(container_name, force=True)

        # 4. Prepare dedicated isolated preview network
        preview_network = os.environ.get("DEVFORGE_PREVIEW_NETWORK", "devforge-preview-net")
        self._ensure_preview_network(preview_network)

        # 5. Assemble hardened Docker execution arguments
        cmd = [
            "docker",
            "run",
            "-d",
            "--name",
            container_name,
            "--label",
            "devforge.preview=true",
            "--label",
            f"devforge.session={session_id}",
            "--label",
            f"devforge.project={project_id}",
            "--label",
            f"devforge.user={user_id or 'anonymous'}",
            "--network",
            preview_network,
            "-p",
            f"{LOOPBACK_HOST}:{host_port}:{launch_spec.container_port}",
            "-v",
            f"{workspace.project_dir.resolve()}:/workspace:ro",
            "-w",
            "/workspace",
            f"--memory={min(512, max(128, memory_limit_mb))}m",
            f"--cpus={min(1.0, max(0.1, cpu_quota))}",
            "--pids-limit=64",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--user",
            "1000:1000",
            "--security-opt",
            "no-new-privileges:true",
            "--cap-drop",
            "ALL",
            "--add-host=metadata.google.internal:127.0.0.1",
            "--add-host=169.254.169.254:127.0.0.1",
            "--add-host=169.254.169.253:127.0.0.1",
            "--add-host=100.100.100.200:127.0.0.1",
            "--add-host=metadata:127.0.0.1",
            "--add-host=instance-data:127.0.0.1",
            "--add-host=devforge-backend:127.0.0.1",
            "--add-host=backend:127.0.0.1",
            "--add-host=devforge-db:127.0.0.1",
            "--add-host=db:127.0.0.1",
            "--add-host=devforge-redis:127.0.0.1",
            "--add-host=redis:127.0.0.1",
            "--add-host=devforge-execution:127.0.0.1",
            "--add-host=execution-service:127.0.0.1",
            "--add-host=devforge-browser:127.0.0.1",
            "--add-host=browser-service:127.0.0.1",
            "--add-host=host.docker.internal:127.0.0.1",
            "--add-host=gateway.docker.internal:127.0.0.1",
            image_tag,
            *launch_spec.entry_command,
        ]

        logger.info("Launching preview container %s: %s", container_name, " ".join(cmd))
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=12.0, shell=False)
            if proc.returncode != 0:
                PortManager.release_port(host_port)
                err = proc.stderr.strip() or "Docker failed to launch preview container."
                raise PreviewLaunchError(f"Container launch failed: {err}")

            container_id = proc.stdout.strip()[:12] or container_name
        except subprocess.TimeoutExpired:
            PortManager.release_port(host_port)
            raise PreviewLaunchError("Docker command timed out while starting preview container.")
        except Exception as exc:
            PortManager.release_port(host_port)
            raise PreviewLaunchError(f"Failed to start preview container: {exc}")

        # 5. Probe readiness via loopback HTTP healthcheck
        is_healthy = self._poll_healthcheck(preview_url, timeout=healthcheck_timeout)

        return PreviewLaunchResult(
            session_id=session_id,
            container_id=container_id,
            container_name=container_name,
            host_port=host_port,
            container_port=launch_spec.container_port,
            preview_url=preview_url,
            runtime=launch_spec.runtime,
            entry_command=launch_spec.entry_command,
            is_healthy=is_healthy,
            status="running" if is_healthy else "starting",
        )

    def _poll_healthcheck(self, preview_url: str, timeout: float = 8.0) -> bool:
        """Polls the loopback HTTP endpoint until an HTTP response is received or timeout expires."""
        start = time.time()
        while (time.time() - start) < timeout:
            try:
                resp = httpx.get(preview_url, timeout=1.0, follow_redirects=True)
                # Any HTTP status response means the application is up and accepting connections
                if resp.status_code is not None:
                    logger.info("Preview healthcheck succeeded for %s (status %d)", preview_url, resp.status_code)
                    return True
            except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError):
                time.sleep(0.4)
            except Exception as exc:
                logger.debug("Healthcheck probe error: %s", exc)
                time.sleep(0.4)
        logger.warning("Preview healthcheck timed out for %s after %.1fs", preview_url, timeout)
        return False

    def stop_preview(self, container_name_or_id: str, host_port: int | None = None) -> bool:
        """Gracefully stops and removes a running preview container, releasing its allocated port."""
        stopped = self.adapter.stop_container(container_name_or_id, timeout_seconds=2)
        removed = self.adapter.remove_container(container_name_or_id, force=True)
        if host_port:
            PortManager.release_port(host_port)
        logger.info("Preview container %s stopped (stopped=%s, removed=%s)", container_name_or_id, stopped, removed)
        return stopped or removed

    def get_preview_status(self, container_name_or_id: str) -> dict[str, Any]:
        """Inspects container state via Docker CLI."""
        try:
            proc = subprocess.run(
                ["docker", "inspect", "--format", "{{json .State}}", container_name_or_id],
                capture_output=True,
                text=True,
                timeout=4.0,
                shell=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                import json

                state = json.loads(proc.stdout.strip())
                return {
                    "running": state.get("Running", False),
                    "status": state.get("Status", "unknown"),
                    "exit_code": state.get("ExitCode"),
                    "started_at": state.get("StartedAt"),
                    "finished_at": state.get("FinishedAt"),
                }
            return {"running": False, "status": "stopped"}
        except Exception as exc:
            logger.warning("Failed to inspect container %s: %s", container_name_or_id, exc)
            return {"running": False, "status": "unknown", "error": str(exc)}

    def get_preview_logs(self, container_name_or_id: str, tail: int = 100) -> str:
        """Retrieves raw container output logs."""
        try:
            proc = subprocess.run(
                ["docker", "logs", "--tail", str(tail), container_name_or_id],
                capture_output=True,
                text=True,
                timeout=4.0,
                shell=False,
            )
            return f"{proc.stdout}\n{proc.stderr}".strip()
        except Exception as exc:
            return f"Failed to retrieve container logs: {exc}"

