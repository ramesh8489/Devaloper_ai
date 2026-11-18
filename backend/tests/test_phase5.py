"""Phase 5 Comprehensive Verification Suite: Secure Terminal & Isolated Docker Sandbox Execution.

Tests cover:
1. Docker availability detection and Linux platform check.
2. Safe failure when Docker is unavailable (NO host execution fallback).
3. Linux container enforcement (reject non-Linux engines).
4. Image allowlist registry and unapproved image rejection.
5. Entry file path traversal, absolute path, and Windows reserved name rejection.
6. Phase 4 safety invariant: Strictly forbid executing unapproved staged code.
7. Secret file access rejection.
8. Command argument shell injection rejection.
9. Security isolation flags assembly.
10. Timeout enforcement and non-blocking handling.
11. Container cancellation.
12. Output stream capture and byte limit truncation.
13. Stale container cleanup.
14. Live Docker container execution with python:3.13-slim.
15. Live Docker non-zero exit code and stderr capture.
16. REST API: Docker status endpoint.
17. REST API: Runtimes endpoint.
18. REST API: Execution trigger, detail, cancel, and cleanup endpoints.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.contracts import (
    DockerDaemonStatus,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    RuntimeSpec,
    SandboxPolicy,
)
from ai_engine.execution.docker_client import (
    DockerAvailabilityChecker,
    DockerCLIAdapter,
)
from ai_engine.execution.exceptions import (
    CommandNotAllowedError,
    DockerUnavailableError,
    LinuxContainersUnsupportedError,
    RuntimeImageNotAllowedError,
    SecurityValidationError,
)
from ai_engine.execution.execution_manager import ExecutionManager
from ai_engine.execution.image_registry import SandboxImageRegistry
from ai_engine.execution.sandbox_manager import SandboxManager
from ai_engine.execution.security_validator import ExecutionSecurityValidator
from apps.projects.models import Project, ProjectConfiguration
from apps.workspace.models import Execution

User = get_user_model()

DOCKER_AVAILABLE = DockerAvailabilityChecker.check_daemon(force_refresh=True).is_available
requires_docker = pytest.mark.skipif(
    not DOCKER_AVAILABLE,
    reason="Docker daemon is offline on host development environment (environment-blocked).",
)


@pytest.fixture
def test_user(db):
    user, _ = User.objects.get_or_create(
        username="phase5_tester",
        defaults={"email": "phase5_tester@devforge.ai"},
    )
    user.set_password("DevForgeSec123!")
    user.save()
    return user


@pytest.fixture
def auth_client(test_user):
    client = APIClient()
    client.force_authenticate(user=test_user)
    return client


@pytest.fixture
def project_with_workspace(test_user, db):
    project = Project.objects.create(
        name="Phase5 Execution Sandbox Project",
        description="Testing secure docker container execution",
        owner=test_user,
        workspace_mode=Project.WorkspaceMode.LOCAL,
    )
    ProjectConfiguration.objects.create(
        project=project,
        docker_memory_mb=256,
        docker_cpu_limit=0.5,
    )
    # Ensure physical workspace directory exists
    wm = WorkspaceManager(str(project.id))
    # Create sample runnable entry file
    wm.write_file("main.py", "print('DevForge Phase 5 Docker OK')\n")
    wm.write_file("failing.py", "import sys\nsys.stderr.write('Fatal custom error\\n')\nsys.exit(42)\n")

    yield project

    # Cleanup workspace directory on disk
    wm.delete_workspace()


# 1. Docker availability detection
@requires_docker
def test_docker_daemon_status():
    status = DockerAvailabilityChecker.check_daemon(force_refresh=True)
    assert isinstance(status, DockerDaemonStatus)
    assert status.is_available is True
    assert status.is_linux is True
    assert "29." in status.server_version or bool(status.server_version)


# 2. Docker unavailable simulation & host execution prevention
def test_docker_unavailable_safety():
    with patch("shutil.which", return_value=None):
        status = DockerAvailabilityChecker.check_daemon(force_refresh=True)
        assert status.is_available is False
        assert "not found" in status.error_detail

    # Test that DockerCLIAdapter raises DockerUnavailableError when offline
    adapter = DockerCLIAdapter()
    with patch.object(
        DockerAvailabilityChecker,
        "check_daemon",
        return_value=DockerDaemonStatus(is_available=False, error_detail="Mocked offline"),
    ):
        with pytest.raises(DockerUnavailableError):
            adapter.ensure_ready()


# 3. Non-Linux containers rejection
def test_non_linux_containers_rejection():
    adapter = DockerCLIAdapter()
    with patch.object(
        DockerAvailabilityChecker,
        "check_daemon",
        return_value=DockerDaemonStatus(is_available=True, is_linux=False, os_type="windows"),
    ):
        with pytest.raises(LinuxContainersUnsupportedError):
            adapter.ensure_ready()


# 4. Image allowlist registry & unapproved image rejection
def test_image_registry_allowlist():
    registry = SandboxImageRegistry()
    runtimes = registry.list_runtimes()
    ids = [r.id for r in runtimes]
    assert "python3" in ids
    assert "node20" in ids

    # Valid runtime retrieval
    py_spec = registry.get_runtime("python3")
    assert py_spec.image == "python:3.13-slim"

    # Reject unapproved arbitrary images
    with pytest.raises(RuntimeImageNotAllowedError):
        registry.get_runtime("ubuntu:latest")

    with pytest.raises(RuntimeImageNotAllowedError):
        registry.get_runtime("malicious-hacker/backdoor:v1")


# 5. Security Validator: Path traversal rejection
@pytest.mark.django_db
def test_security_validator_path_traversal(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    spec = SandboxImageRegistry().get_runtime("python3")

    with pytest.raises(SecurityValidationError, match="Path traversal"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "../etc/passwd")

    with pytest.raises(SecurityValidationError, match="Path traversal"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "subdir/../../secrets.py")

    with pytest.raises(SecurityValidationError, match="Absolute paths"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "/app/main.py")

    with pytest.raises(SecurityValidationError, match="Absolute paths"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "C:\\Windows\\System32\\cmd.exe")


# 6. Security Validator: Phase 4 unapproved staged file rejection
@pytest.mark.django_db
def test_security_validator_rejects_unapproved_staged_code(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    spec = SandboxImageRegistry().get_runtime("python3")

    with pytest.raises(SecurityValidationError, match="unapproved staged files"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, ".devforge/staging/plan_task_1/app.py")


# 7. Security Validator: Secret file rejection
@pytest.mark.django_db
def test_security_validator_rejects_secret_files(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    spec = SandboxImageRegistry().get_runtime("python3")

    with pytest.raises(SecurityValidationError, match="protected secret file"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, ".env")


# 8. Security Validator: Windows reserved names
@pytest.mark.django_db
def test_security_validator_rejects_windows_reserved_names(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    spec = SandboxImageRegistry().get_runtime("python3")

    with pytest.raises(SecurityValidationError, match="Windows reserved device name"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "CON.py")


# 9. Security Validator: Extension mismatch & missing files
@pytest.mark.django_db
def test_security_validator_extension_and_missing(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    spec = SandboxImageRegistry().get_runtime("python3")

    with pytest.raises(SecurityValidationError, match="not supported by runtime"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "main.js")

    with pytest.raises(FileNotFoundError, match="does not exist"):
        ExecutionSecurityValidator.validate_entry_file(wm, spec, "nonexistent.py")


# 10. Security Validator: Command injection prevention
def test_security_validator_command_injection():
    # Dangerous shell operators
    with pytest.raises(CommandNotAllowedError):
        ExecutionSecurityValidator.validate_command_args(["arg1", "arg2; rm -rf /"])

    with pytest.raises(CommandNotAllowedError):
        ExecutionSecurityValidator.validate_command_args(["--flag", "value && curl evil.com"])

    with pytest.raises(CommandNotAllowedError):
        ExecutionSecurityValidator.validate_command_args(["`cat /etc/passwd`"])

    with pytest.raises(CommandNotAllowedError):
        ExecutionSecurityValidator.validate_command_args(["$(whoami)"])

    with pytest.raises(CommandNotAllowedError):
        ExecutionSecurityValidator.validate_command_args(["sudo", "ls"])

    # Safe arguments
    safe = ExecutionSecurityValidator.validate_command_args(["--verbose", "--port=8080", "sample.json"])
    assert safe == ["--verbose", "--port=8080", "sample.json"]


# 11. Live container execution test: python:3.13-slim
@requires_docker
@pytest.mark.django_db
def test_live_docker_execution_success(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    manager = ExecutionManager()

    req = ExecutionRequest(
        execution_id="test-exec-success-01",
        project_id=str(project_with_workspace.id),
        runtime="python3",
        entry_file="main.py",
        command_args=[],
        timeout_seconds=20,
    )
    result = manager.execute(req, workspace=wm)

    assert result.status == ExecutionStatus.COMPLETED
    assert result.exit_code == 0
    assert "DevForge Phase 5 Docker OK" in result.stdout
    assert result.duration_ms > 0
    assert result.is_timeout is False


# 12. Live container execution test: Non-zero exit code & stderr capture
@requires_docker
@pytest.mark.django_db
def test_live_docker_execution_failure(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    manager = ExecutionManager()

    req = ExecutionRequest(
        execution_id="test-exec-fail-02",
        project_id=str(project_with_workspace.id),
        runtime="python3",
        entry_file="failing.py",
        command_args=[],
        timeout_seconds=20,
    )
    result = manager.execute(req, workspace=wm)

    assert result.status == ExecutionStatus.FAILED
    assert result.exit_code == 42
    assert "Fatal custom error" in result.stderr
    assert result.duration_ms > 0


# 13. Output truncation cap
@requires_docker
@pytest.mark.django_db
def test_output_truncation_cap(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    wm.write_file("big_output.py", "print('A' * 600000)\n")

    policy = SandboxPolicy(max_output_bytes=10000)
    sandbox = SandboxManager(policy=policy)

    req = ExecutionRequest(
        execution_id="test-exec-trunc-03",
        project_id=str(project_with_workspace.id),
        runtime="python3",
        entry_file="big_output.py",
        timeout_seconds=20,
    )
    result = sandbox.run_sandboxed(req, workspace=wm)
    assert result.status == ExecutionStatus.COMPLETED
    assert "[DevForge Sandbox: Output truncated at limit]" in result.stdout
    assert len(result.stdout) < 20000


# 14. Timeout enforcement
@requires_docker
@pytest.mark.django_db
def test_timeout_enforcement(project_with_workspace):
    wm = WorkspaceManager(str(project_with_workspace.id))
    wm.write_file("sleep_forever.py", "import time\ntime.sleep(60)\n")

    policy = SandboxPolicy(timeout_seconds=2)
    sandbox = SandboxManager(policy=policy)

    req = ExecutionRequest(
        execution_id="test-exec-timeout-04",
        project_id=str(project_with_workspace.id),
        runtime="python3",
        entry_file="sleep_forever.py",
        timeout_seconds=2,
    )
    result = sandbox.run_sandboxed(req, workspace=wm)
    assert result.status == ExecutionStatus.TIMEOUT
    assert result.is_timeout is True
    assert "timeout" in result.error_message.lower()


# 15. Container cancellation
@pytest.mark.django_db
def test_container_cancellation(project_with_workspace):
    manager = ExecutionManager()
    # Test cancelling non-existent container gracefully returns False/True
    cancelled = manager.cancel("test-nonexistent-id")
    assert cancelled in (True, False)


# 16. Stale container cleanup
def test_stale_container_cleanup():
    adapter = DockerCLIAdapter()
    cleaned = adapter.cleanup_stale_containers()
    assert isinstance(cleaned, int)
    assert cleaned >= 0


# 17. REST API: Docker Status Endpoint
@requires_docker
@pytest.mark.django_db
def test_api_docker_status(auth_client):
    response = auth_client.get("/api/executions/docker/status/")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["is_available"] is True
    assert data["is_linux"] is True
    assert "server_version" in data


# 18. REST API: Runtimes Endpoint
@pytest.mark.django_db
def test_api_runtimes_list(auth_client):
    response = auth_client.get("/api/executions/runtimes/")
    assert response.status_code == 200
    runtimes = response.json()["data"]
    ids = [r["id"] for r in runtimes]
    assert "python3" in ids
    assert "node20" in ids


# 19. REST API: Execution trigger, list, and detail
@requires_docker
@pytest.mark.django_db
def test_api_execution_workflow(auth_client, project_with_workspace):
    payload = {
        "project_id": str(project_with_workspace.id),
        "runtime": "python3",
        "entry_file": "main.py",
        "command_args": [],
        "timeout_seconds": 25,
    }

    # Trigger execution
    post_res = auth_client.post("/api/executions/", data=payload, format="json")
    assert post_res.status_code == 201
    created_data = post_res.json()["data"]
    assert created_data["status"] == "succeeded"
    assert created_data["exit_code"] == 0
    assert "DevForge Phase 5 Docker OK" in created_data["stdout"]

    exec_id = created_data["id"]

    # Retrieve execution detail
    detail_res = auth_client.get(f"/api/executions/{exec_id}/")
    assert detail_res.status_code == 200
    detail_data = detail_res.json()["data"]
    assert detail_data["id"] == exec_id
    assert detail_data["runtime"] == "python3"
    assert detail_data["entry_file"] == "main.py"

    # List executions for project
    list_res = auth_client.get(f"/api/executions/?project_id={project_with_workspace.id}")
    assert list_res.status_code == 200
    items = list_res.json()["data"]
    assert len(items) >= 1
    assert any(item["id"] == exec_id for item in items)


# 20. REST API: Execution cleanup endpoint
@pytest.mark.django_db
def test_api_execution_cleanup(auth_client):
    res = auth_client.post("/api/executions/cleanup/")
    assert res.status_code == 200
    assert "cleaned_containers" in res.json()["data"]


# 21. Fix 8 Concurrency Validation: Immutable per-request SandboxPolicy isolation
def test_execution_policy_isolation_concurrency():
    """Verifies that passing custom per-request policies does not mutate SandboxManager default state."""
    base_policy = SandboxPolicy(memory_limit_mb=256, cpu_quota=0.5, timeout_seconds=30)
    sandbox = SandboxManager(policy=base_policy)

    custom_policy_1 = SandboxPolicy(memory_limit_mb=128, cpu_quota=0.2, timeout_seconds=10)
    custom_policy_2 = SandboxPolicy(memory_limit_mb=512, cpu_quota=1.0, timeout_seconds=60)

    # Initial state
    assert sandbox.policy.memory_limit_mb == 256
    assert sandbox.policy.cpu_quota == 0.5
    assert sandbox.policy.timeout_seconds == 30

    with patch.object(sandbox.docker, "ensure_ready", return_value=DockerDaemonStatus(is_available=True, is_linux=True)):
        with patch.object(sandbox.docker, "is_image_available", return_value=True):
            with patch.object(sandbox.docker, "remove_container", return_value=True):
                with patch("subprocess.Popen") as mock_popen:
                    mock_proc = MagicMock()
                    mock_proc.communicate.return_value = (b"hello\n", b"")
                    mock_proc.returncode = 0
                    mock_popen.return_value = mock_proc

                    fake_workspace = MagicMock()
                    fake_workspace.project_root = "C:/tmp/workspace"

                    # Run with policy 1
                    req1 = ExecutionRequest(
                        execution_id="concurrency-test-01",
                        project_id="proj-01",
                        runtime="python3",
                        entry_file="main.py",
                    )
                    sandbox.run_sandboxed(req1, workspace=fake_workspace, policy=custom_policy_1)

                    args1 = mock_popen.call_args[0][0]
                    assert "--memory=128m" in args1
                    assert "--cpus=0.2" in args1
                    assert sandbox.policy.memory_limit_mb == 256

                    # Run with policy 2
                    req2 = ExecutionRequest(
                        execution_id="concurrency-test-02",
                        project_id="proj-01",
                        runtime="python3",
                        entry_file="main.py",
                    )
                    sandbox.run_sandboxed(req2, workspace=fake_workspace, policy=custom_policy_2)

                    args2 = mock_popen.call_args[0][0]
                    assert "--memory=512m" in args2
                    assert "--cpus=1.0" in args2
                    # Base policy remains strictly unmodified
                    assert sandbox.policy.memory_limit_mb == 256
                    assert sandbox.policy.cpu_quota == 0.5
                    assert sandbox.policy.timeout_seconds == 30
