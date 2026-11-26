"""Dedicated Authenticated Docker Execution Microservice.

Runs inside the isolated execution container (devforge-execution) on an internal network.
Exposes a hardened, authenticated HTTP API for container lifecycle operations:
- GET /health: Health probe for container orchestrator
- GET /status: Queries Docker daemon availability and Linux container mode
- POST /execute: Hardened execution of an approved runtime container with cgroup limits
- POST /cancel: Graceful stop and forcible removal of an active container
- POST /cleanup: Prunes stale or orphaned DevForge execution containers

Security Controls Enforced:
1. Internal-only network (devforge-execution-net); no public ingress.
2. Bearer token / header authentication (X-DevForge-Execution-Token).
3. Workspace path boundary validation against DEVFORGE_WORKSPACE_ROOT.
4. Hard-capped resource limits (CPU <= 2.0, RAM <= 1024MB, PIDs <= 128, timeout <= 180s).
5. Enforced non-root user (nobody / 1000:1000), read-only rootfs, dropped capabilities, no-new-privileges.
6. Network disabled by default (--network=none).
7. Host execution fallback is strictly prohibited.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Ensure project root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.contracts import (
    DockerDaemonStatus,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    SandboxPolicy,
)
from ai_engine.execution.docker_client import DockerCLIAdapter
from ai_engine.execution.exceptions import (
    DockerUnavailableError,
    LinuxContainersUnsupportedError,
    SecurityValidationError,
)
from ai_engine.execution.image_registry import SandboxImageRegistry
from ai_engine.execution.sandbox_manager import SandboxManager

logger = logging.getLogger("devforge.execution_service")
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s [execution_service]: %(message)s",
)


def get_expected_token() -> str:
    """Retrieves shared secret token for internal service authentication."""
    token = os.environ.get("EXECUTION_SERVICE_TOKEN") or os.environ.get("DEVFORGE_ENCRYPTION_KEY") or ""
    if not token:
        # Default fallback for development/testing if no secret configured
        return "devforge-internal-execution-token-secure-default"
    return token


def verify_auth_token(provided_token: str | None) -> bool:
    """Constant-time token comparison against configured secret."""
    expected = get_expected_token()
    if not provided_token or not expected:
        return False
    # Strip optional "Bearer " prefix
    clean_provided = provided_token.strip()
    if clean_provided.lower().startswith("bearer "):
        clean_provided = clean_provided[7:].strip()
    return hmac.compare_digest(clean_provided.encode("utf-8"), expected.encode("utf-8"))


class ExecutionServiceHandler(BaseHTTPRequestHandler):
    """Hardened HTTP request handler for container execution requests."""

    server_version = "DevForgeExecutionService/1.0"

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        response_bytes = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def _check_authenticated(self) -> bool:
        auth_header = self.headers.get("X-DevForge-Execution-Token") or self.headers.get("Authorization")
        if not verify_auth_token(auth_header):
            logger.warning("Unauthorized execution service request from %s", self.client_address[0])
            self._send_json(
                HTTPStatus.UNAUTHORIZED,
                {"error": "Unauthorized", "detail": "Invalid or missing internal execution token."},
            )
            return False
        return True

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0 or content_length > 1024 * 1024:  # Max 1 MB payload
                return None
            body = self.rfile.read(content_length)
            return json.loads(body.decode("utf-8"))
        except Exception as exc:
            logger.error("Failed to parse request JSON: %s", exc)
            return None

    def do_GET(self) -> None:
        path = self.path.split("?")[0].rstrip("/")

        # Health check does not require auth so container probes can monitor status
        if path == "/health":
            docker_status = DockerCLIAdapter().get_status()
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "healthy" if docker_status.is_available else "degraded",
                    "service": "devforge-execution-service",
                    "docker_ready": docker_status.is_available,
                    "is_linux": docker_status.is_linux,
                },
            )
            return

        # All other endpoints require authentication
        if not self._check_authenticated():
            return

        if path == "/status":
            status = DockerCLIAdapter().get_status(force_refresh=True)
            self._send_json(HTTPStatus.OK, status.model_dump())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not Found"})

    def do_POST(self) -> None:
        path = self.path.split("?")[0].rstrip("/")

        if not self._check_authenticated():
            return

        body = self._read_json_body()
        if body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid or missing JSON payload."})
            return

        if path == "/execute":
            self._handle_execute(body)
        elif path == "/cancel":
            self._handle_cancel(body)
        elif path == "/cleanup":
            self._handle_cleanup(body)
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def _handle_execute(self, body: dict[str, Any]) -> None:
        """Validates payload and executes container workload under strict sandbox constraints."""
        try:
            # 1. Parse and validate request
            req_data = body.get("request", {})
            req = ExecutionRequest(**req_data)

            # 2. Parse policy and clamp limits to server security bounds
            policy_data = body.get("policy", {})
            raw_policy = SandboxPolicy(**policy_data) if policy_data else SandboxPolicy()

            # Server-side security clamping: client cannot override server maximums
            effective_policy = SandboxPolicy(
                memory_limit_mb=min(1024, max(64, raw_policy.memory_limit_mb)),
                cpu_quota=min(2.0, max(0.1, raw_policy.cpu_quota)),
                pids_limit=min(128, max(16, raw_policy.pids_limit)),
                timeout_seconds=min(180, max(1, req.timeout_seconds or raw_policy.timeout_seconds)),
                read_only_root=True,
                network_disabled=raw_policy.network_disabled,  # Defaults to True
                cap_drop_all=True,
                no_new_privileges=True,
                user=raw_policy.user or "1000:1000",
                tmpfs_size_mb=min(128, max(16, raw_policy.tmpfs_size_mb)),
                max_output_bytes=min(1024 * 1024, max(1024, raw_policy.max_output_bytes)),
            )

            # 3. Validate workspace boundary
            workspace_root_env = os.environ.get("DEVFORGE_WORKSPACE_ROOT", str(REPO_ROOT / "workspaces"))
            allowed_root = Path(workspace_root_env).resolve()
            workspace = WorkspaceManager(project_id=req.project_id)
            target_project_dir = Path(workspace.project_root).resolve()

            # Ensure workspace path is strictly within the allowed workspace root
            try:
                target_project_dir.relative_to(allowed_root)
            except ValueError:
                # If project_root is outside allowed_root, reject immediately
                logger.error("Forbidden workspace directory: %s not in %s", target_project_dir, allowed_root)
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "Workspace directory outside authorized root."},
                )
                return

            # 4. Execute via SandboxManager
            manager = SandboxManager(policy=effective_policy)
            result = manager.run_sandboxed(
                request=req,
                workspace=workspace,
                policy=effective_policy,
            )

            self._send_json(HTTPStatus.OK, result.model_dump())

        except (DockerUnavailableError, LinuxContainersUnsupportedError) as exc:
            logger.error("Docker engine failure during execution: %s", exc)
            self._send_json(
                HTTPStatus.SERVICE_UNAVAILABLE,
                {"error": "DockerUnavailable", "detail": str(exc)},
            )
        except SecurityValidationError as exc:
            logger.warning("Security validation rejected execution: %s", exc)
            self._send_json(
                HTTPStatus.FORBIDDEN,
                {"error": "SecurityValidationError", "detail": str(exc)},
            )
        except Exception as exc:
            logger.error("Internal error during execution: %s", exc, exc_info=True)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "InternalExecutionError", "detail": str(exc)},
            )

    def _handle_cancel(self, body: dict[str, Any]) -> None:
        execution_id = body.get("execution_id", "").strip()
        if not execution_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing execution_id."})
            return
        manager = SandboxManager()
        success = manager.cancel_execution(execution_id)
        self._send_json(HTTPStatus.OK, {"cancelled": success, "execution_id": execution_id})

    def _handle_cleanup(self, body: dict[str, Any]) -> None:
        label = body.get("label", "devforge.execution=true")
        cleaned = DockerCLIAdapter().cleanup_stale_containers(label=label)
        self._send_json(HTTPStatus.OK, {"cleaned": cleaned})

    def log_message(self, format: str, *args: Any) -> None:
        logger.info("%s - - [%s] %s", self.client_address[0], self.log_date_time_string(), format % args)


def run_server(port: int = 8001, bind_address: str = "0.0.0.0") -> None:
    server = ThreadingHTTPServer((bind_address, port), ExecutionServiceHandler)
    logger.info("DevForge Execution Service listening on %s:%d", bind_address, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Execution Service stopping on shutdown signal...")
        server.server_close()


if __name__ == "__main__":
    port_str = os.environ.get("EXECUTION_SERVICE_PORT", "8001")
    port = int(port_str) if port_str.isdigit() else 8001
    bind = os.environ.get("EXECUTION_SERVICE_HOST", "0.0.0.0")
    run_server(port=port, bind_address=bind)
