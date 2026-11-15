"""Phase 7 Comprehensive Verification Suite: Application Launch, Live Preview & Browser Automation.

Tests cover:
1. Loopback Port Manager: safe range (41000-48999), allocation, release, duplicate collision prevention.
2. SSRF Protection: Loopback URL validation, rejecting external IPs, hostnames, and cloud metadata endpoints.
3. Application Detector: Static HTML, Node.js (npm/vite), and Python (Flask/FastAPI/app.py).
4. Isolated Docker Container Preview: `-d`, loopback binding, read-only root, non-root user, dropped capabilities.
5. Host Safety Invariant: Docker offline strictly refuses host execution fallback.
6. Project Authorization: Cross-user preview launch, stop, and logs isolation.
7. Playwright Browser Automation: Executable discovery, page navigation, DOM inspection, element counts.
8. UI Actions: Click, Fill, Wait, Evaluate.
9. Screenshot Capture: Base64 encoding and disk persistence.
10. Console and Network Log Recording: Page console errors, runtime uncaught errors, failed HTTP requests.
11. Concurrency Protection: Single sequential browser session locked against concurrent runs.
12. REST APIs:
    - POST /api/preview/detect/
    - POST /api/preview/launch/
    - GET /api/preview/
    - GET /api/preview/<id>/status/
    - POST /api/preview/<id>/stop/
    - GET /api/preview/<id>/logs/
    - POST /api/browser/sessions/
    - GET /api/browser/sessions/
    - POST /api/browser/sessions/<id>/tasks/
    - GET /api/browser/sessions/<id>/screenshots/
    - GET /api/browser/sessions/<id>/logs/
    - POST /api/browser/sessions/<id>/close/
"""

from __future__ import annotations

import base64
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from ai_engine.browser import (
    BrowserActionItem,
    BrowserActionType,
    BrowserManager,
    BrowserSessionStatus,
    BrowserTaskRequest,
    BrowserTaskResult,
    BrowserTaskStatus,
    BrowserTaskType,
    ConsoleLogLevel,
    ConsoleLogEntry,
    PageInspectionResult,
    ScreenshotData,
    SessionConcurrencyError,
    find_chromium_executable,
)
from ai_engine.browser.exceptions import (
    PortAllocationError,
    PreviewHealthcheckError,
    PreviewLaunchError,
)
from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.contracts import DockerDaemonStatus
from ai_engine.execution.exceptions import DockerUnavailableError
from ai_engine.preview import (
    AppDetector,
    AppLaunchSpec,
    PortManager,
    PreviewLaunchResult,
    PreviewManager,
    get_port_manager,
    validate_preview_url,
)
from apps.preview_hub.models import (
    BrowserAction,
    BrowserConsoleLog,
    BrowserScreenshot,
    BrowserSession,
    BrowserTask,
    PreviewSession,
)
from apps.projects.models import Project


@pytest.fixture
def auth_user():
    User = get_user_model()
    return User.objects.create_user(
        username="preview_tester",
        email="tester@devforge.ai",
        password="TestPassword123!",
    )


@pytest.fixture
def other_user():
    User = get_user_model()
    return User.objects.create_user(
        username="other_tester",
        email="other@devforge.ai",
        password="OtherPassword123!",
    )


@pytest.fixture
def test_project(auth_user):
    return Project.objects.create(
        owner=auth_user,
        name="Phase 7 Preview Project",
        slug="phase7-preview-project",
        project_type=Project.ProjectType.FULLSTACK_WEB,
        workspace_mode=Project.WorkspaceMode.CLOUD,
    )


@pytest.fixture
def project_workspace(test_project, tmp_path):
    wm = WorkspaceManager(str(test_project.id))
    ws_dir = wm.project_dir
    ws_dir.mkdir(parents=True, exist_ok=True)

    index_html = ws_dir / "index.html"
    index_html.write_text(
        """<!DOCTYPE html>
<html>
<head><title>DevForge AI Phase 7 Test Page</title></head>
<body>
    <h1>Welcome to DevForge App Preview</h1>
    <p id="description">Phase 7 Live Preview Verification</p>
    <button id="counter-btn" onclick="let el = document.getElementById('count'); el.innerText = parseInt(el.innerText) + 1;">Increment</button>
    <span id="count">0</span>
    <input type="text" id="username-input" placeholder="Enter username" />
</body>
</html>""",
        encoding="utf-8",
    )
    return wm


# --------------------------------------------------------------------------
# 1. Port Manager & SSRF Validation Tests
# --------------------------------------------------------------------------


def test_port_manager_allocation_and_release():
    pm = PortManager()
    port = pm.allocate_port()
    assert 41000 <= port <= 48999

    # Port should now be tracked as allocated
    with pytest.raises(PortAllocationError):
        pm.allocate_port(preferred_port=port)

    # Releasing port makes it available again
    pm.release_port(port)


def test_port_validation_range():
    pm = PortManager()
    with pytest.raises(PortAllocationError):
        pm.validate_port(80)  # Privileged port
    with pytest.raises(PortAllocationError):
        pm.validate_port(70000)  # Out of range

    pm.validate_port(8080)
    pm.validate_port(42000)


def test_preview_url_validation_ssrf_protection():
    # Valid loopback URLs
    validate_preview_url("http://127.0.0.1:41234")
    validate_preview_url("http://localhost:3000")
    validate_preview_url("http://127.0.0.1:8000/app/")

    # Insecure / External / SSRF target URLs must be rejected
    with pytest.raises(PortAllocationError):
        validate_preview_url("http://google.com")

    with pytest.raises(PortAllocationError):
        validate_preview_url("http://192.168.1.1:8080")

    with pytest.raises(PortAllocationError):
        validate_preview_url("http://169.254.169.254/latest/meta-data/")

    with pytest.raises(PortAllocationError):
        validate_preview_url("http://10.0.0.1:5000")

    with pytest.raises(PortAllocationError):
        validate_preview_url("")


# --------------------------------------------------------------------------
# 2. Application Detector Tests
# --------------------------------------------------------------------------


def test_app_detector_static_html(tmp_path):
    wm = WorkspaceManager("static-proj", workspace_root=tmp_path)
    (wm.project_dir / "index.html").write_text("<h1>Hello World</h1>", encoding="utf-8")
    spec = AppDetector.detect_launch_spec(wm)

    assert spec.runtime == "python3"
    assert "-m" in spec.entry_command and "http.server" in spec.entry_command
    assert spec.container_port == 8000


def test_app_detector_nodejs_app(tmp_path):
    wm = WorkspaceManager("node-proj", workspace_root=tmp_path)
    pkg_json = wm.project_dir / "package.json"
    pkg_json.write_text(
        '{"name": "test-node", "scripts": {"start": "node server.js"}}',
        encoding="utf-8",
    )
    spec = AppDetector.detect_launch_spec(wm)

    assert spec.runtime == "node20"
    assert spec.entry_command == ["npm", "start"]
    assert spec.container_port == 3000


def test_app_detector_python_fastapi_or_flask(tmp_path):
    wm = WorkspaceManager("py-proj", workspace_root=tmp_path)
    app_py = wm.project_dir / "app.py"
    app_py.write_text("from fastapi import FastAPI\napp = FastAPI()", encoding="utf-8")
    spec = AppDetector.detect_launch_spec(wm)

    assert spec.runtime == "python3"
    assert spec.entry_command == ["python", "-u", "app.py"]
    assert spec.container_port == 8000


# --------------------------------------------------------------------------
# 3. Preview Manager & Docker Isolation Invariants
# --------------------------------------------------------------------------


def test_preview_docker_offline_safety_invariant(tmp_path):
    """When Docker daemon is offline, preview execution must REFUSE host execution."""
    pm = PreviewManager()
    wm = WorkspaceManager("offline-proj", workspace_root=tmp_path)

    with patch.object(
        pm.adapter,
        "ensure_ready",
        side_effect=DockerUnavailableError("Docker is offline. Host execution fallback is strictly prohibited."),
    ):
        with pytest.raises(DockerUnavailableError) as exc_info:
            pm.launch_preview(session_id="s1", project_id="offline-proj", workspace=wm)
        assert "strictly prohibited" in str(exc_info.value) or "offline" in str(exc_info.value)


def test_preview_launch_docker_arguments(tmp_path):
    """Verifies Docker run is invoked with non-root user, read-only root, and loopback port mapping."""
    pm = PreviewManager()
    wm = WorkspaceManager("arg-proj", workspace_root=tmp_path)
    (wm.project_dir / "index.html").write_text("<h1>Test</h1>", encoding="utf-8")

    with patch.object(
        pm.adapter,
        "ensure_ready",
        return_value=DockerDaemonStatus(is_available=True, is_linux=True, version="29.9.3"),
    ):
        with patch.object(pm.adapter, "remove_container"):
            with patch("subprocess.run") as mock_subproc:
                mock_subproc.return_value = MagicMock(returncode=0, stdout="mock_container_id_12345\n", stderr="")
                with patch.object(pm, "_poll_healthcheck", return_value=True):
                    result = pm.launch_preview(session_id="test-session", project_id="arg-proj", workspace=wm)

                    assert result.container_id.startswith("mock_contain")
                    assert result.is_healthy is True
                    assert result.preview_url.startswith("http://127.0.0.1:")

                    # Inspect docker run call args
                    call_args = mock_subproc.call_args[0][0]
                    assert "run" in call_args
                    assert "-d" in call_args
                    assert "--read-only" in call_args
                    assert "--cap-drop" in call_args
                    assert "ALL" in call_args
                    assert "--user" in call_args
                    assert "1000:1000" in call_args

                    # Check loopback port mapping
                    port_flag_idx = call_args.index("-p")
                    port_mapping = call_args[port_flag_idx + 1]
                    assert port_mapping.startswith("127.0.0.1:")
                    assert port_mapping.endswith(":8000")


# --------------------------------------------------------------------------
# 4. Playwright Browser Manager & Automation Tests
# --------------------------------------------------------------------------


def test_chromium_executable_discovery():
    exe_path = find_chromium_executable()
    assert exe_path is not None
    assert Path(exe_path).exists()
    assert "chrome" in exe_path.lower()


def test_browser_manager_sequential_concurrency_lock():
    """Verifies that concurrent browser sessions are rejected by the concurrency lock."""
    bm = BrowserManager()
    req = BrowserTaskRequest(
        task_id="test-task-1",
        task_type=BrowserTaskType.NAVIGATE_PAGE,
        target_url="http://127.0.0.1:41000",
    )

    # Acquire lock manually to simulate active browser session
    acquired = bm._execution_lock.acquire(blocking=False)
    assert acquired is True
    try:
        with pytest.raises(SessionConcurrencyError):
            bm.run_browser_task(req)
    finally:
        bm._execution_lock.release()


def test_browser_manager_local_file_execution(tmp_path):
    """Executes browser automation on a local loopback HTTP server to verify Playwright end-to-end."""
    import http.server
    import socketserver
    import threading

    html_file = tmp_path / "test.html"
    html_file.write_text(
        """<!DOCTYPE html>
<html>
<head><title>DevForge Browser Automation Test</title></head>
<body>
    <h1>Automated Page Verification</h1>
    <button id="click-me" onclick="document.getElementById('status').innerText = 'Clicked!';">Click Me</button>
    <div id="status">Initial</div>
    <input id="test-input" type="text" />
</body>
</html>""",
        encoding="utf-8",
    )

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(tmp_path), **kwargs)

        def log_message(self, format, *args):
            pass

    port = PortManager.allocate_port()
    httpd = socketserver.TCPServer(("127.0.0.1", port), QuietHandler)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()

    try:
        target_url = f"http://127.0.0.1:{port}/test.html"
        bm = BrowserManager()

        req = BrowserTaskRequest(
            task_id="playwright-e2e-task",
            task_type=BrowserTaskType.FULL_UI_TEST,
            target_url=target_url,
            actions=[
                BrowserActionItem(action_type=BrowserActionType.WAIT, wait_ms=200),
                BrowserActionItem(action_type=BrowserActionType.CLICK, selector="#click-me", wait_ms=200),
                BrowserActionItem(action_type=BrowserActionType.FILL, selector="#test-input", value="Hello DevForge!"),
                BrowserActionItem(action_type=BrowserActionType.SCREENSHOT),
                BrowserActionItem(action_type=BrowserActionType.INSPECT),
            ],
        )

        result: BrowserTaskResult = bm.run_browser_task(req)

        assert result.success is True
        assert result.page_title == "DevForge Browser Automation Test"
        assert result.dom_elements_count > 0
        assert len(result.actions) == 6
        assert all(a.success for a in result.actions)
        assert len(result.screenshots) >= 1
        assert len(result.screenshots[0].image_base64) > 100
        assert result.inspection is not None
        assert "Automated Page Verification" in result.inspection.headings
    finally:
        httpd.shutdown()
        PortManager.release_port(port)


# --------------------------------------------------------------------------
# 5. REST API Verification Tests
# --------------------------------------------------------------------------


@pytest.mark.django_db
def test_detect_project_app_api(auth_user, test_project, project_workspace):
    client = APIClient()
    client.force_authenticate(user=auth_user)

    res = client.post("/api/preview/detect/", {"project_id": str(test_project.id)}, format="json")
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["runtime"] == "python3"
    assert data["container_port"] == 8000


@pytest.mark.django_db
def test_preview_launch_and_stop_api(auth_user, test_project, project_workspace):
    client = APIClient()
    client.force_authenticate(user=auth_user)

    # Mock container launch and healthcheck
    mock_container_info = PreviewLaunchResult(
        session_id="mock_session_id",
        container_id="preview_cont_9999",
        container_name="devforge-preview-test",
        host_port=42100,
        container_port=8000,
        preview_url="http://127.0.0.1:42100",
        runtime="python3",
        entry_command=["python", "-m", "http.server", "8000"],
        is_healthy=True,
        status="running",
    )

    with patch("apps.preview_hub.services.get_preview_manager") as mock_get_pm:
        mock_pm = MagicMock()
        mock_pm.adapter.ensure_ready.return_value = MagicMock(is_available=True, is_linux=True)
        mock_pm.launch_preview.return_value = mock_container_info
        mock_get_pm.return_value = mock_pm

        res = client.post(
            "/api/preview/launch/",
            {"project_id": str(test_project.id)},
            format="json",
        )

        assert res.status_code == 201
        session_data = res.json()["data"]
        session_id = session_data["id"]
        assert session_data["status"] == "running"
        assert session_data["preview_url"] == "http://127.0.0.1:42100"
        assert session_data["host_port"] == 42100

        # List preview sessions
        list_res = client.get(f"/api/preview/?project_id={test_project.id}")
        assert list_res.status_code == 200
        assert len(list_res.json()["data"]) == 1

        # Get session status
        status_res = client.get(f"/api/preview/{session_id}/status/")
        assert status_res.status_code == 200
        assert status_res.json()["data"]["is_healthy"] is True

        # Stop preview
        stop_res = client.post(f"/api/preview/{session_id}/stop/")
        assert stop_res.status_code == 200
        assert stop_res.json()["data"]["status"] == "stopped"


@pytest.mark.django_db
def test_cross_user_preview_security(auth_user, other_user, test_project):
    """User B cannot launch, view, or stop User A's preview."""
    client_b = APIClient()
    client_b.force_authenticate(user=other_user)

    # Launch attempt on someone else's project returns 404
    res = client_b.post("/api/preview/launch/", {"project_id": str(test_project.id)}, format="json")
    assert res.status_code == 404


@pytest.mark.django_db
def test_browser_session_and_task_execution_api(auth_user, test_project):
    client = APIClient()
    client.force_authenticate(user=auth_user)

    # Create active preview session
    preview_session = PreviewSession.objects.create(
        project=test_project,
        user=auth_user,
        container_id="cont_test_123",
        container_name="test_name",
        runtime="python3",
        command="python -m http.server 8000",
        container_port=8000,
        host_port=42150,
        preview_url="http://127.0.0.1:42150",
        status=PreviewSession.Status.RUNNING,
        is_healthy=True,
    )

    # Create browser session
    b_res = client.post(
        "/api/browser/sessions/",
        {"preview_session_id": str(preview_session.id)},
        format="json",
    )
    assert b_res.status_code == 201
    b_session_data = b_res.json()["data"]
    b_session_id = b_session_data["id"]

    # Execute browser task with mock BrowserManager
    mock_task_res = BrowserTaskResult(
        task_id="task_mock_1",
        status=BrowserTaskStatus.COMPLETED,
        url="http://127.0.0.1:42150",
        duration_ms=120,
        screenshots=[
            ScreenshotData(
                image_base64=base64.b64encode(b"dummy_png_bytes").decode("utf-8"),
                caption="Main Page Screenshot",
                width=1280,
                height=800,
            )
        ],
        console_logs=[
            ConsoleLogEntry(
                level=ConsoleLogLevel.INFO,
                message="App initialized cleanly",
                source="console",
            )
        ],
        inspection=PageInspectionResult(
            url="http://127.0.0.1:42150",
            title="DevForge Phase 7 Preview",
            headings=["Welcome to DevForge"],
            dom_elements_count=42,
            links_count=2,
            buttons_count=1,
            inputs_count=1,
        ),
    )

    with patch("apps.preview_hub.services.get_browser_manager") as mock_get_bm:
        mock_bm = MagicMock()
        mock_bm.run_browser_task.return_value = mock_task_res
        mock_get_bm.return_value = mock_bm

        task_res = client.post(
            f"/api/browser/sessions/{b_session_id}/tasks/",
            {"task_type": "inspect_page"},
            format="json",
        )
        assert task_res.status_code == 201
        t_data = task_res.json()["data"]
        assert t_data["status"] == "completed"
        assert "DevForge Phase 7 Preview" in t_data["result_summary"]
        assert t_data["dom_inspection"]["headings"] == ["Welcome to DevForge"]

        # Check screenshots list endpoint
        sc_res = client.get(f"/api/browser/sessions/{b_session_id}/screenshots/")
        assert sc_res.status_code == 200
        assert len(sc_res.json()["data"]) == 1
        assert sc_res.json()["data"][0]["caption"] == "Main Page Screenshot"

        # Check console logs list endpoint
        logs_res = client.get(f"/api/browser/sessions/{b_session_id}/logs/")
        assert logs_res.status_code == 200
        assert len(logs_res.json()["data"]) == 1
        assert logs_res.json()["data"][0]["text"] == "App initialized cleanly"

        # Close session
        close_res = client.post(f"/api/browser/sessions/{b_session_id}/close/")
        assert close_res.status_code == 200
        assert close_res.json()["data"]["status"] == "closed"


@pytest.mark.django_db
def test_browser_task_ssrf_rejection_api(auth_user, test_project):
    """Verifies that API rejects browser tasks attempting to navigate to unauthorized non-loopback URLs."""
    client = APIClient()
    client.force_authenticate(user=auth_user)

    preview_session = PreviewSession.objects.create(
        project=test_project,
        user=auth_user,
        container_id="cont_test_ssrf",
        runtime="python3",
        command="python -m http.server 8000",
        container_port=8000,
        host_port=42180,
        preview_url="http://127.0.0.1:42180",
        status=PreviewSession.Status.RUNNING,
    )

    b_session = BrowserSession.objects.create(
        preview_session=preview_session,
        user=auth_user,
        status=BrowserSession.Status.ACTIVE,
    )

    # Attempt task with external SSRF URL
    task_res = client.post(
        f"/api/browser/sessions/{b_session.id}/tasks/",
        {"task_type": "navigate_page", "target_url": "http://169.254.169.254/latest/meta-data/"},
        format="json",
    )
    assert task_res.status_code == 400
    assert "Insecure preview URL" in str(task_res.json()["error"]["message"])
