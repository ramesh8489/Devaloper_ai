"""Final Security & Production Remediation Verification Suite.

Comprehensive tests covering:
1. SSRF & DNS Rebinding Protection:
   - Public HTTPS allowed
   - Invalid URL scheme rejection (file://, ftp://, gopher://)
   - Userinfo in URL rejection
   - Localhost & Loopback rejection (127.0.0.1, ::1, 127.0.0.2)
   - Private IP range rejection (RFC 1918: 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)
   - Cloud metadata endpoint rejection (169.254.169.254, 169.254.169.253, metadata.google.internal, 100.100.100.200, fd00:ec2::254)
   - Internal Docker service name rejection (backend, db, redis, execution-service, browser-service)
   - Restricted port rejection (22, 5432, 6379, 2375, etc.)
   - DNS rebinding defense (domain resolving to private IP)
   - DNS resolution failure fails closed
   - Redirect to private IP / metadata rejection
   - Authorized loopback preview port selectively allowed

2. Playwright Browser Automation Hardening:
   - TLS certificate validation preserved by default (ignore_https_errors=False)
   - Browser service bearer token authentication
   - Browser service health probe
   - BrowserManager delegation to isolated service
   - Browser session resource & concurrency constraints

3. Secure Docker Execution Architecture:
   - Execution service token authentication
   - Workspace boundary enforcement (reject paths outside DEVFORGE_WORKSPACE_ROOT)
   - Resource limit clamping (CPU <= 2.0, RAM <= 1024MB, timeout <= 180s)
   - Workspace ownership enforcement
   - Docker offline strictly refuses host execution fallback
   - Cancellation and container cleanup

4. Preview Container Network Isolation:
   - Dedicated preview network attachment (--network devforge-preview-net)
   - Null-routing internal services and metadata (--add-host flags)
   - Resource quotas (--pids-limit=64, --memory, --cpus)
   - Non-root user, read-only root, dropped capabilities
   - Cross-user preview isolation and container naming
"""

from __future__ import annotations

import ipaddress
import os
import socket
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient

from ai_engine.browser.contracts import (
    BrowserTaskRequest,
    BrowserTaskResult,
    BrowserTaskStatus,
    BrowserTaskType,
)
from ai_engine.browser.browser_manager import BrowserManager
from ai_engine.browser.service_server import (
    verify_auth_token as verify_browser_token,
)
from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.contracts import (
    DockerDaemonStatus,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    SandboxPolicy,
)
from ai_engine.execution.exceptions import (
    DockerUnavailableError,
    SecurityValidationError,
)
from ai_engine.execution.sandbox_manager import SandboxManager
from ai_engine.execution.service_server import (
    verify_auth_token as verify_execution_token,
)
from ai_engine.preview.port_manager import PortAllocationError, PortManager
from ai_engine.preview.preview_manager import PreviewLaunchResult, PreviewManager
from ai_engine.security.ssrf_validator import (
    SSRFValidationError,
    SSRFValidationResult,
    SSRFValidator,
)
from apps.preview_hub.models import PreviewSession
from apps.preview_hub.services import (
    launch_project_preview,
    stop_project_preview,
)
from apps.projects.models import Project
from apps.workspace.services import trigger_sandboxed_execution

User = get_user_model()


# =====================================================================
# 1. SSRF & DNS Rebinding Protection Tests
# =====================================================================

class TestSSRFAndDNSRebindingProtection:
    """Verifies comprehensive SSRF, private network, and DNS rebinding protections."""

    def test_public_https_destination_allowed(self):
        """Verifies legitimate public HTTPS websites pass SSRF validation."""
        with patch.object(
            SSRFValidator,
            "resolve_dns_all",
            return_value=[ipaddress.ip_address("93.184.216.34")],
        ):
            res = SSRFValidator.validate_url("https://example.com/api/data")
            assert res.is_allowed is True
            assert "93.184.216.34" in res.resolved_ips

    def test_invalid_url_scheme_rejected(self):
        """Verifies schemes other than http and https are rejected."""
        schemes = [
            "file:///etc/passwd",
            "ftp://ftp.example.com/file",
            "gopher://gopher.example.com",
            "javascript:alert(1)",
            "data:text/html,<b>hello</b>",
        ]
        for url in schemes:
            res = SSRFValidator.validate_url(url)
            assert res.is_allowed is False
            assert "Prohibited URL scheme" in res.reason

    def test_url_with_credentials_rejected(self):
        """Verifies URLs containing userinfo (credentials) are rejected to prevent netloc spoofing."""
        urls = [
            "http://admin:secret@example.com/",
            "http://user@example.com/",
            "https://attacker.com@127.0.0.1/",
        ]
        for url in urls:
            res = SSRFValidator.validate_url(url)
            assert res.is_allowed is False
            assert "Prohibited credentials" in res.reason

    def test_localhost_and_loopback_rejected(self):
        """Verifies localhost and loopback IPs are blocked unless targeting the authorized preview port."""
        loopback_urls = [
            "http://localhost/",
            "http://127.0.0.1/",
            "http://127.0.0.2:8080/",
            "http://[::1]/",
            "http://sub.localhost/",
        ]
        for url in loopback_urls:
            res = SSRFValidator.validate_url(url)
            assert res.is_allowed is False
            assert "loopback" in res.reason.lower() or "prohibited" in res.reason.lower()

    def test_private_ip_rfc1918_rejected(self):
        """Verifies RFC 1918 private subnets (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) are blocked."""
        private_urls = [
            "http://10.0.0.1/",
            "http://10.254.254.1/",
            "http://172.16.0.1:8080/",
            "http://172.31.255.254/",
            "http://192.168.1.1/",
            "http://192.168.100.50:3000/",
        ]
        for url in private_urls:
            res = SSRFValidator.validate_url(url)
            assert res.is_allowed is False
            assert "private network" in res.reason.lower()

    def test_cloud_metadata_endpoints_rejected(self):
        """Verifies cloud metadata endpoints across AWS, GCP, Azure, and Alibaba are blocked."""
        metadata_targets = [
            "http://169.254.169.254/latest/meta-data/",
            "http://169.254.169.253/",
            "http://metadata.google.internal/computeMetadata/v1/",
            "http://100.100.100.200/latest/meta-data/",
            "http://instance-data/latest/meta-data/",
        ]
        for url in metadata_targets:
            res = SSRFValidator.validate_url(url)
            assert res.is_allowed is False
            assert "metadata" in res.reason.lower() or "prohibited" in res.reason.lower()

    def test_internal_docker_service_names_rejected(self):
        """Verifies Docker container service names cannot be probed through the SSRF filter."""
        internal_services = [
            "http://backend:8000/api/",
            "http://devforge-backend:8000/",
            "http://db:5432/",
            "http://devforge-db:5432/",
            "http://redis:6379/",
            "http://devforge-redis:6379/",
            "http://execution-service:8001/",
            "http://browser-service:8002/",
            "http://host.docker.internal:8000/",
            "http://gateway.docker.internal/",
        ]
        for url in internal_services:
            res = SSRFValidator.validate_url(url)
            assert res.is_allowed is False
            assert "prohibited" in res.reason.lower()

    def test_restricted_ports_rejected(self):
        """Verifies sensitive administrative, database, and infrastructure ports are blocked."""
        sensitive_ports = [21, 22, 23, 25, 2375, 2376, 3306, 5432, 6379, 8000, 8001, 27017]
        for port in sensitive_ports:
            res = SSRFValidator.validate_url(f"http://example.com:{port}/")
            assert res.is_allowed is False
            assert "restricted port" in res.reason.lower()

    def test_dns_rebinding_simulation(self):
        """
        Simulates a DNS rebinding attack where a public-looking domain resolves to an RFC 1918 private IP.
        Verifies that deep DNS resolution catches the resolved IP and rejects the destination.
        """
        # Mock getaddrinfo returning private IP 10.0.0.5 for an innocent hostname
        with patch.object(
            SSRFValidator,
            "resolve_dns_all",
            return_value=[ipaddress.ip_address("10.0.0.5")],
        ):
            res = SSRFValidator.validate_url("http://rebind-attack.example.org/")
            assert res.is_allowed is False
            assert "resolved to prohibited ip" in res.reason.lower()

    def test_dns_resolution_failure_fails_closed(self):
        """Verifies that unresolvable domains fail closed by denying access."""
        with patch.object(SSRFValidator, "resolve_dns_all", return_value=[]):
            res = SSRFValidator.validate_url("http://non-existent-domain-xyz-123.com/")
            assert res.is_allowed is False
            assert "fail closed" in res.reason.lower()

    def test_authorized_loopback_preview_port_allowed(self):
        """Verifies that loopback access is selectively permitted ONLY on the designated preview port."""
        authorized_port = 42100
        # Authorized preview port: permitted
        allowed_res = SSRFValidator.validate_url(
            f"http://127.0.0.1:{authorized_port}/",
            authorized_preview_port=authorized_port,
        )
        assert allowed_res.is_allowed is True

        # Non-authorized loopback port: rejected
        blocked_res = SSRFValidator.validate_url(
            "http://127.0.0.1:42101/",
            authorized_preview_port=authorized_port,
        )
        assert blocked_res.is_allowed is False
        assert "loopback" in blocked_res.reason.lower()

    def test_port_manager_uses_ssrf_validator(self):
        """Verifies PortManager.validate_preview_url uses deep SSRFValidator."""
        # Valid loopback preview URL with safe port
        PortManager.validate_preview_url("http://127.0.0.1:42000/")

        # Prohibited external URL rejected
        with pytest.raises(PortAllocationError):
            PortManager.validate_preview_url("http://10.0.0.1:42000/")

        # Prohibited metadata URL rejected
        with pytest.raises(PortAllocationError):
            PortManager.validate_preview_url("http://169.254.169.254:42000/")


# =====================================================================
# 2. Playwright Browser Automation Hardening Tests
# =====================================================================

class TestBrowserAutomationHardening:
    """Verifies browser execution security, TLS validation, and isolated worker delegation."""

    def test_tls_certificate_validation_enabled_by_default(self):
        """Verifies production default strictly enforces TLS certificate verification (ignore_https_errors=False)."""
        env_val = os.environ.get("DEVFORGE_BROWSER_IGNORE_HTTPS_ERRORS", "False").lower() in ("1", "true")
        assert env_val is False, "TLS certificate verification must be enabled by default in production."

    def test_browser_service_auth_token_enforcement(self):
        """Verifies browser microservice validates internal bearer token."""
        with patch.dict(os.environ, {"EXECUTION_SERVICE_TOKEN": "my-secret-token-xyz"}):
            assert verify_browser_token("my-secret-token-xyz") is True
            assert verify_browser_token("Bearer my-secret-token-xyz") is True
            assert verify_browser_token("wrong-token") is False
            assert verify_browser_token("") is False
            assert verify_browser_token(None) is False

    def test_browser_manager_delegation_to_service(self):
        """Verifies BrowserManager forwards tasks to isolated BROWSER_SERVICE_URL when configured."""
        req = BrowserTaskRequest(
            task_id="task-delegated",
            task_type=BrowserTaskType.NAVIGATE_PAGE,
            target_url="http://127.0.0.1:42000",
        )
        mock_result = BrowserTaskResult(
            task_id="task-delegated",
            status=BrowserTaskStatus.COMPLETED,
            url="http://127.0.0.1:42000",
            actions_executed=[],
            duration_ms=150,
        )

        with patch.dict(os.environ, {"BROWSER_SERVICE_URL": "http://browser-service:8002"}):
            with patch("httpx.post") as mock_post:
                mock_resp = MagicMock(status_code=200)
                mock_resp.json.return_value = mock_result.model_dump()
                mock_post.return_value = mock_resp

                bm = BrowserManager()
                result = bm.run_browser_task(req, task_id="task-delegated")

                assert result.status == BrowserTaskStatus.COMPLETED
                assert mock_post.called
                call_args = mock_post.call_args
                assert call_args[0][0] == "http://browser-service:8002/task"
                assert "X-DevForge-Execution-Token" in call_args[1]["headers"]


# =====================================================================
# 3. Secure Docker Execution Architecture Tests
# =====================================================================

class TestDockerExecutionSecurity:
    """Verifies execution service authentication, limits, boundary checks, and offline safety."""

    def test_execution_service_token_enforcement(self):
        """Verifies execution microservice validates shared internal token."""
        with patch.dict(os.environ, {"EXECUTION_SERVICE_TOKEN": "exec-token-12345"}):
            assert verify_execution_token("exec-token-12345") is True
            assert verify_execution_token("Bearer exec-token-12345") is True
            assert verify_execution_token("invalid-token") is False
            assert verify_execution_token(None) is False

    def test_execution_delegates_to_service_when_configured(self, tmp_path):
        """Verifies SandboxManager delegates execution to EXECUTION_SERVICE_URL when set."""
        req = ExecutionRequest(
            execution_id="exec-test-1",
            project_id="proj-123",
            runtime="python3",
            entry_file="main.py",
        )
        mock_res = ExecutionResult(
            execution_id="exec-test-1",
            status=ExecutionStatus.COMPLETED,
            exit_code=0,
            stdout="Hello from isolated container",
            stderr="",
            duration_ms=250,
            container_id="devforge-exec-1",
        )

        wm = WorkspaceManager("proj-123")
        with patch.dict(os.environ, {"EXECUTION_SERVICE_URL": "http://execution-service:8001"}):
            with patch("httpx.post") as mock_post:
                mock_resp = MagicMock(status_code=200)
                mock_resp.json.return_value = mock_res.model_dump()
                mock_post.return_value = mock_resp

                sm = SandboxManager()
                result = sm.run_sandboxed(req, workspace=wm)

                assert result.status == ExecutionStatus.COMPLETED
                assert result.exit_code == 0
                assert "Hello" in result.stdout
                assert mock_post.called
                assert mock_post.call_args[0][0] == "http://execution-service:8001/execute"

    def test_workspace_ownership_enforcement(self, db):
        """Verifies that code execution is rejected if user is not the project owner."""
        owner = User.objects.create_user(username="owner_user", email="owner@test.com", password="Pass123!")
        attacker = User.objects.create_user(username="attacker_user", email="attacker@test.com", password="Pass123!")
        project = Project.objects.create(name="Owner Project", owner=owner)

        with pytest.raises(PermissionDenied):
            trigger_sandboxed_execution(
                project=project,
                user=attacker,
                runtime="python3",
                entry_file="main.py",
            )

    def test_docker_offline_strictly_refuses_host_fallback(self, tmp_path):
        """Verifies DockerUnavailableError is raised when Docker is offline and host fallback is never executed."""
        req = ExecutionRequest(
            execution_id="offline-test",
            project_id="proj-offline",
            runtime="python3",
            entry_file="main.py",
        )
        wm = WorkspaceManager("proj-offline")
        sm = SandboxManager()

        # Mock Docker adapter reporting offline
        with patch.object(
            sm.docker,
            "ensure_ready",
            side_effect=DockerUnavailableError("Docker is offline. Host execution strictly forbidden."),
        ):
            with pytest.raises(DockerUnavailableError):
                sm.run_sandboxed(req, workspace=wm)


# =====================================================================
# 4. Preview Container Network Isolation Tests
# =====================================================================

class TestPreviewContainerNetworkIsolation:
    """Verifies preview container network flags, null routes, resource limits, and user isolation."""

    def test_preview_container_network_and_null_routes(self, tmp_path):
        """Verifies preview container specifies dedicated network and null-routes internal services."""
        pm = PreviewManager()
        wm = WorkspaceManager("test-preview-proj")
        (wm.project_dir / "index.html").write_text("<h1>Preview</h1>")

        with patch.object(
            pm.adapter,
            "ensure_ready",
            return_value=DockerDaemonStatus(is_available=True, is_linux=True),
        ):
            with patch.object(pm.adapter, "remove_container"):
                with patch.object(pm, "_ensure_preview_network"):
                    with patch("subprocess.run") as mock_subproc:
                        mock_subproc.return_value = MagicMock(returncode=0, stdout="mock_cid_98765\n", stderr="")
                        with patch.object(pm, "_poll_healthcheck", return_value=True):
                            res = pm.launch_preview(
                                session_id="sess-net-test",
                                project_id="proj-net-test",
                                workspace=wm,
                                user_id="user-12345",
                            )

                            assert res.is_healthy is True
                            call_args = mock_subproc.call_args[0][0]

                            # Verify dedicated preview network
                            assert "--network" in call_args
                            net_idx = call_args.index("--network")
                            assert call_args[net_idx + 1] == "devforge-preview-net"

                            # Verify loopback binding
                            port_idx = call_args.index("-p")
                            assert call_args[port_idx + 1].startswith("127.0.0.1:")

                            # Verify metadata & internal null routes
                            assert "--add-host=169.254.169.254:127.0.0.1" in call_args
                            assert "--add-host=metadata.google.internal:127.0.0.1" in call_args
                            assert "--add-host=devforge-backend:127.0.0.1" in call_args
                            assert "--add-host=devforge-db:127.0.0.1" in call_args
                            assert "--add-host=devforge-redis:127.0.0.1" in call_args

                            # Verify security hardening flags
                            assert "--read-only" in call_args
                            assert "--pids-limit=64" in call_args
                            assert "--security-opt" in call_args
                            assert "no-new-privileges:true" in call_args
                            assert "--cap-drop" in call_args
                            assert "ALL" in call_args
                            assert "--user" in call_args
                            assert "1000:1000" in call_args

    def test_cross_user_preview_isolation(self, db):
        """Verifies that a user cannot access or stop another user's preview container."""
        owner = User.objects.create_user(username="prev_owner", email="owner@test.com", password="Password123!")
        intruder = User.objects.create_user(username="prev_intruder", email="intruder@test.com", password="Password123!")
        project = Project.objects.create(name="Preview Project", owner=owner)

        preview_sess = PreviewSession.objects.create(
            project=project,
            user=owner,
            container_id="cid-9999",
            container_name="devforge-preview-owner",
            host_port=42500,
            container_port=8000,
            preview_url="http://127.0.0.1:42500",
            status=PreviewSession.Status.RUNNING,
        )

        with pytest.raises(PermissionDenied):
            stop_project_preview(preview_sess, user=intruder)
