"""Docker CLI client adapter and availability checker for sandboxed container execution."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
from typing import Any

from ai_engine.execution.contracts import DockerDaemonStatus
from ai_engine.execution.exceptions import (
    DockerUnavailableError,
    LinuxContainersUnsupportedError,
)

logger = logging.getLogger(__name__)


class DockerAvailabilityChecker:
    """Verifies Docker CLI installation, daemon connectivity, and Linux container support."""

    _cached_status: DockerDaemonStatus | None = None
    _last_check_time: float = 0.0
    _CACHE_TTL_SECONDS: float = 8.0

    @classmethod
    def check_daemon(cls, force_refresh: bool = False) -> DockerDaemonStatus:
        """
        Queries Docker Engine status. Results are cached briefly to avoid
        excessive subprocess overhead during rapid UI status polls.
        """
        now = time.time()
        if not force_refresh and cls._cached_status is not None:
            if (now - cls._last_check_time) < cls._CACHE_TTL_SECONDS:
                return cls._cached_status

        # Check if remote dedicated execution service is configured
        service_url = os.environ.get("EXECUTION_SERVICE_URL", "").rstrip("/")
        if service_url:
            token = os.environ.get("EXECUTION_SERVICE_TOKEN") or os.environ.get("DEVFORGE_ENCRYPTION_KEY") or ""
            headers = {"X-DevForge-Execution-Token": token}
            try:
                import httpx
                resp = httpx.get(f"{service_url}/status", headers=headers, timeout=5.0)
                if resp.status_code == 200:
                    status = DockerDaemonStatus(**resp.json())
                else:
                    status = DockerDaemonStatus(
                        is_available=False,
                        error_detail=f"Execution service returned HTTP {resp.status_code}: {resp.text[:120]}",
                    )
            except Exception as exc:
                status = DockerDaemonStatus(
                    is_available=False,
                    error_detail=f"Failed to connect to execution service at {service_url}: {exc}",
                )
            cls._cached_status = status
            cls._last_check_time = now
            return status

        # 1. Verify docker executable in PATH
        docker_path = shutil.which("docker")
        if not docker_path:
            status = DockerDaemonStatus(
                is_available=False,
                error_detail="Docker CLI executable was not found in system PATH. Please ensure Docker Desktop is installed.",
            )
            cls._cached_status = status
            cls._last_check_time = now
            return status

        # 2. Check docker version with JSON format
        try:
            proc = subprocess.run(
                ["docker", "version", "--format", "{{json .}}"],
                capture_output=True,
                text=True,
                timeout=6.0,
                shell=False,
            )
        except subprocess.TimeoutExpired:
            status = DockerDaemonStatus(
                is_available=False,
                error_detail="Docker daemon query timed out after 6 seconds. The daemon may be starting or unresponsive.",
            )
            cls._cached_status = status
            cls._last_check_time = now
            return status
        except Exception as exc:
            status = DockerDaemonStatus(
                is_available=False,
                error_detail=f"Failed to execute Docker CLI: {exc}",
            )
            cls._cached_status = status
            cls._last_check_time = now
            return status

        if proc.returncode != 0:
            err = proc.stderr.strip() or "Docker daemon is not running or unreachable."
            status = DockerDaemonStatus(
                is_available=False,
                error_detail=f"Docker daemon connection failed: {err}",
            )
            cls._cached_status = status
            cls._last_check_time = now
            return status

        # 3. Parse JSON output
        try:
            ver_data = json.loads(proc.stdout)
            server_data = ver_data.get("Server") or {}
            server_version = str(server_data.get("Version") or "")
            api_version = str(server_data.get("ApiVersion") or "")
            server_os = str(server_data.get("Os") or "").lower()
        except Exception:
            # Fallback to plain version if JSON parsing fails
            server_version = "Unknown"
            api_version = "Unknown"
            server_os = "linux"

        is_linux = (server_os == "linux")

        # 4. Optional quick docker info to obtain running counts
        containers_running = 0
        images_count = 0
        try:
            info_proc = subprocess.run(
                ["docker", "info", "--format", "{{json .}}"],
                capture_output=True,
                text=True,
                timeout=4.0,
                shell=False,
            )
            if info_proc.returncode == 0:
                info_data = json.loads(info_proc.stdout)
                containers_running = int(info_data.get("ContainersRunning") or 0)
                images_count = int(info_data.get("Images") or 0)
                if not server_os:
                    server_os = str(info_data.get("OSType") or "").lower()
                    is_linux = (server_os == "linux")
        except Exception:
            pass  # Non-critical stats

        error_detail = ""
        if not is_linux:
            error_detail = (
                f"Docker is currently configured for '{server_os}' containers. "
                "DevForge AI strictly requires Linux containers. Please switch to Linux containers in Docker Desktop."
            )

        status = DockerDaemonStatus(
            is_available=True,
            server_version=server_version,
            api_version=api_version,
            os_type=server_os,
            is_linux=is_linux,
            containers_running=containers_running,
            images_count=images_count,
            error_detail=error_detail,
        )
        cls._cached_status = status
        cls._last_check_time = now
        return status


class DockerCLIAdapter:
    """Safe, hardened adapter executing Docker CLI commands via argument arrays without shell interpolation."""

    def __init__(self, availability_checker: type[DockerAvailabilityChecker] | None = None) -> None:
        self.checker = availability_checker or DockerAvailabilityChecker

    def get_status(self, force_refresh: bool = False) -> DockerDaemonStatus:
        """Returns verified Docker connectivity and platform state."""
        return self.checker.check_daemon(force_refresh=force_refresh)

    def ensure_ready(self) -> DockerDaemonStatus:
        """Verifies Docker is available and running Linux containers, raising appropriate exceptions if not."""
        status = self.get_status()
        if not status.is_available:
            raise DockerUnavailableError(f"Docker is offline or unavailable: {status.error_detail}")
        if not status.is_linux:
            raise LinuxContainersUnsupportedError(f"Unsupported container platform: {status.error_detail}")
        return status

    def is_image_available(self, image_tag: str) -> bool:
        """Checks whether the requested container image is already present in the local image cache."""
        try:
            proc = subprocess.run(
                ["docker", "images", "-q", image_tag],
                capture_output=True,
                text=True,
                timeout=25.0,
                shell=False,
            )
            return proc.returncode == 0 and bool(proc.stdout.strip())
        except Exception as exc:
            logger.warning("Failed to check image availability for %s: %s", image_tag, exc)
            return False

    def pull_image(self, image_tag: str, timeout_seconds: int = 180) -> bool:
        """Pulls an approved image with a designated timeout."""
        try:
            proc = subprocess.run(
                ["docker", "pull", image_tag],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                shell=False,
            )
            return proc.returncode == 0
        except Exception as exc:
            logger.error("Failed to pull image %s: %s", image_tag, exc)
            return False

    def stop_container(self, container_name_or_id: str, timeout_seconds: int = 2) -> bool:
        """Stops a running container quickly."""
        try:
            proc = subprocess.run(
                ["docker", "stop", "-t", str(timeout_seconds), container_name_or_id],
                capture_output=True,
                text=True,
                timeout=timeout_seconds + 4.0,
                shell=False,
            )
            return proc.returncode == 0
        except Exception as exc:
            logger.warning("Failed to stop container %s: %s", container_name_or_id, exc)
            return False

    def remove_container(self, container_name_or_id: str, force: bool = True) -> bool:
        """Removes a container by name or id."""
        try:
            cmd = ["docker", "rm"]
            if force:
                cmd.append("-f")
            cmd.append(container_name_or_id)
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, shell=False)
            return proc.returncode == 0
        except Exception as exc:
            logger.warning("Failed to remove container %s: %s", container_name_or_id, exc)
            return False

    def list_labeled_containers(self, label: str = "devforge.execution=true") -> list[str]:
        """Lists IDs of containers matching a specific DevForge label."""
        try:
            proc = subprocess.run(
                ["docker", "ps", "-aq", "--filter", f"label={label}"],
                capture_output=True,
                text=True,
                timeout=5.0,
                shell=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return [cid.strip() for cid in proc.stdout.strip().splitlines() if cid.strip()]
            return []
        except Exception as exc:
            logger.warning("Failed to list labeled containers: %s", exc)
            return []

    def cleanup_stale_containers(self, label: str = "devforge.execution=true") -> int:
        """Terminates and removes any stale or orphaned DevForge execution containers."""
        cids = self.list_labeled_containers(label=label)
        cleaned = 0
        for cid in cids:
            if self.remove_container(cid, force=True):
                cleaned += 1
        return cleaned
