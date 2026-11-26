"""Service layer for Phase 7 Preview Management & Browser Automation."""

from __future__ import annotations

import base64
import logging
import uuid
from pathlib import Path
from typing import Any

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.browser import (
    BrowserActionItem,
    BrowserActionType,
    BrowserManager,
    BrowserTaskRequest,
    BrowserTaskResult,
    BrowserTaskType,
    ConsoleLogLevel,
    InvalidPreviewURLError,
    SessionConcurrencyError,
)
from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution.docker_client import DockerCLIAdapter
from ai_engine.execution.exceptions import (
    DockerUnavailableError,
    LinuxContainersUnsupportedError,
)
from ai_engine.preview import (
    AppDetector,
    AppLaunchSpec,
    PortAllocationError,
    PortManager,
    PreviewEngineError,
    PreviewHealthcheckError,
    PreviewLaunchError,
    PreviewLaunchResult,
    PreviewManager,
    validate_preview_url,
)
from apps.audit.services import log_audit_event
from apps.preview_hub.models import (
    BrowserAction,
    BrowserConsoleLog,
    BrowserScreenshot,
    BrowserSession,
    BrowserTask,
    PreviewSession,
)
from apps.projects.models import Project

logger = logging.getLogger(__name__)

_preview_manager: PreviewManager | None = None
_browser_manager: BrowserManager | None = None


def get_preview_manager() -> PreviewManager:
    global _preview_manager
    if _preview_manager is None:
        _preview_manager = PreviewManager()
    return _preview_manager


def get_browser_manager() -> BrowserManager:
    global _browser_manager
    if _browser_manager is None:
        _browser_manager = BrowserManager()
    return _browser_manager


def detect_project_app(project: Project, user, request=None) -> dict[str, Any]:
    """Detects application runtime, entry point, and container port from project workspace."""
    user_id = getattr(user, "id", user)
    if project.owner != user and getattr(project, "owner_id", None) != user_id:
        raise PermissionDenied("You do not have access to this project.")

    workspace = WorkspaceManager(str(project.id))
    spec: AppLaunchSpec = AppDetector.detect_launch_spec(workspace)
    return {
        "project_id": str(project.id),
        "runtime": spec.runtime,
        "entry_command": spec.entry_command,
        "container_port": spec.container_port,
        "description": spec.description,
    }


def launch_project_preview(
    project: Project,
    user,
    entry_file: str = "",
    command: list[str] | None = None,
    port: int | None = None,
    timeout_seconds: int = 10,
    request=None,
) -> PreviewSession:
    """Launches an application inside an isolated Docker container with loopback port mapping."""
    user_id = getattr(user, "id", user)
    if project.owner != user and getattr(project, "owner_id", None) != user_id:
        raise PermissionDenied("You do not have access to this project.")

    workspace = WorkspaceManager(str(project.id))

    # CRITICAL INVARIANT: Docker MUST be available and Linux containers supported.
    # Strictly NO Windows host execution fallback.
    manager = get_preview_manager()
    daemon_status = manager.adapter.ensure_ready()
    if not daemon_status.is_available:
        raise DockerUnavailableError("Docker is offline. Host execution fallback is strictly prohibited.")
    if not daemon_status.is_linux:
        raise LinuxContainersUnsupportedError("Docker daemon is not operating in Linux container mode.")

    # Stop any existing active preview session for this project to free ports
    active_sessions = PreviewSession.objects.filter(
        project=project,
        status__in=[PreviewSession.Status.RUNNING, PreviewSession.Status.STARTING],
    )
    for old_session in active_sessions:
        try:
            stop_project_preview(old_session, user, request=request)
        except Exception as exc:
            logger.warning("Failed to gracefully stop existing preview session %s: %s", old_session.id, exc)

    session_id = uuid.uuid4()

    try:
        res: PreviewLaunchResult = manager.launch_preview(
            session_id=str(session_id),
            project_id=str(project.id),
            workspace=workspace,
            custom_entry_file=entry_file,
            custom_command=command if command else None,
            custom_port=port,
            healthcheck_timeout=float(timeout_seconds),
            user_id=str(user.id),
        )

        with transaction.atomic():
            preview_session = PreviewSession.objects.create(
                id=session_id,
                project=project,
                user=user,
                container_id=res.container_id,
                container_name=res.container_name,
                host_port=res.host_port,
                container_port=res.container_port,
                preview_url=res.preview_url,
                runtime=res.runtime,
                entry_file=entry_file,
                command=" ".join(res.entry_command),
                status=PreviewSession.Status.RUNNING if res.is_healthy else PreviewSession.Status.STARTING,
                is_healthy=res.is_healthy,
            )

        log_audit_event(
            action="PREVIEW_LAUNCHED",
            resource_type="PreviewSession",
            resource_id=str(preview_session.id),
            actor=user,
            request=request,
            details={
                "project_id": str(project.id),
                "preview_url": res.preview_url,
                "host_port": res.host_port,
                "container_id": res.container_id[:12],
            },
        )
        return preview_session
    except Exception as exc:
        log_audit_event(
            action="PREVIEW_LAUNCH_FAILED",
            resource_type="PreviewSession",
            resource_id=str(session_id),
            actor=user,
            status="failure",
            request=request,
            details={"project_id": str(project.id), "error": str(exc)},
        )
        raise


def stop_project_preview(preview_session: PreviewSession, user, request=None) -> PreviewSession:
    """Stops the Docker container for a preview session and frees the allocated loopback port."""
    user_id = getattr(user, "id", user)
    is_owner = (
        preview_session.user == user
        or getattr(preview_session, "user_id", None) == user_id
        or preview_session.project.owner == user
        or getattr(preview_session.project, "owner_id", None) == user_id
    )
    if not is_owner:
        raise PermissionDenied("You do not have permission to stop this preview.")

    if preview_session.status in [PreviewSession.Status.STOPPED, PreviewSession.Status.FAILED]:
        return preview_session

    manager = get_preview_manager()
    c_target = preview_session.container_name or preview_session.container_id
    if c_target:
        manager.stop_preview(c_target, host_port=preview_session.host_port)
    elif preview_session.host_port:
        PortManager.release_port(preview_session.host_port)

    preview_session.status = PreviewSession.Status.STOPPED
    preview_session.is_healthy = False
    preview_session.stopped_at = timezone.now()
    preview_session.save(update_fields=["status", "is_healthy", "stopped_at"])

    log_audit_event(
        action="PREVIEW_STOPPED",
        resource_type="PreviewSession",
        resource_id=str(preview_session.id),
        actor=user,
        request=request,
        details={"project_id": str(preview_session.project.id)},
    )
    return preview_session


def get_preview_logs(preview_session: PreviewSession, user, tail: int = 100) -> str:
    """Retrieves container logs for a preview session."""
    user_id = getattr(user, "id", user)
    is_owner = (
        preview_session.user == user
        or getattr(preview_session, "user_id", None) == user_id
        or preview_session.project.owner == user
        or getattr(preview_session.project, "owner_id", None) == user_id
    )
    if not is_owner:
        raise PermissionDenied("You do not have permission to view logs for this preview.")

    c_target = preview_session.container_name or preview_session.container_id
    if not c_target:
        return ""

    manager = get_preview_manager()
    return manager.get_preview_logs(c_target, tail=tail)


def create_browser_session(
    preview_session: PreviewSession,
    user,
    viewport_width: int = 1280,
    viewport_height: int = 720,
    user_agent: str = "",
    request=None,
) -> BrowserSession:
    """Creates a browser session associated with a preview."""
    user_id = getattr(user, "id", user)
    is_owner = (
        preview_session.user == user
        or getattr(preview_session, "user_id", None) == user_id
        or preview_session.project.owner == user
        or getattr(preview_session.project, "owner_id", None) == user_id
    )
    if not is_owner:
        raise PermissionDenied("You do not have access to this preview session.")

    if preview_session.status not in [PreviewSession.Status.RUNNING, PreviewSession.Status.STARTING]:
        raise ValidationError(f"Preview is not running (current status: {preview_session.status}).")

    validate_preview_url(preview_session.preview_url)

    session = BrowserSession.objects.create(
        preview_session=preview_session,
        user=user,
        status=BrowserSession.Status.ACTIVE,
        viewport_width=viewport_width,
        viewport_height=viewport_height,
    )

    log_audit_event(
        action="BROWSER_SESSION_CREATED",
        resource_type="BrowserSession",
        resource_id=str(session.id),
        actor=user,
        request=request,
        details={"preview_id": str(preview_session.id), "url": preview_session.preview_url},
    )
    return session


def run_browser_task(
    browser_session: BrowserSession,
    task_type: str,
    target_url: str = "",
    actions_data: list[dict[str, Any]] | None = None,
    capture_screenshot: bool = True,
    inspect_dom: bool = True,
    user=None,
    request=None,
) -> BrowserTask:
    """Executes a browser automation task (navigation, screenshot, DOM inspection, UI actions)."""
    if user:
        user_id = getattr(user, "id", user)
        is_authorized = (
            browser_session.user == user
            or getattr(browser_session, "user_id", None) == user_id
            or browser_session.preview_session.project.owner == user
            or getattr(browser_session.preview_session.project, "owner_id", None) == user_id
        )
        if not is_authorized:
            raise PermissionDenied("You do not have permission to run tasks on this browser session.")

    if browser_session.status not in [BrowserSession.Status.ACTIVE, BrowserSession.Status.OPEN]:
        raise ValidationError(f"Browser session is {browser_session.status}, cannot run new tasks.")

    resolved_url = target_url or browser_session.preview_session.preview_url
    if not resolved_url:
        raise ValidationError("No target URL specified or available from preview session.")

    # Strictly validate target loopback URL (prevents SSRF/LAN attacks)
    try:
        validate_preview_url(resolved_url)
    except Exception as exc:
        raise ValidationError(f"Invalid preview target URL: {exc}")

    # Build action items
    action_items: list[BrowserActionItem] = []
    if actions_data:
        for idx, act in enumerate(actions_data):
            try:
                action_items.append(
                    BrowserActionItem(
                        action_type=BrowserActionType(act.get("action_type", "wait")),
                        selector=act.get("selector", ""),
                        value=act.get("value", ""),
                        wait_ms=int(act.get("wait_ms", 500)),
                        timeout_ms=int(act.get("timeout_ms", 5000)),
                    )
                )
            except Exception as e:
                raise ValidationError(f"Invalid browser action at index {idx}: {e}")

    # Append screenshot action if requested and not explicitly in actions
    has_screenshot_action = any(a.action_type == BrowserActionType.SCREENSHOT for a in action_items)
    if capture_screenshot and not has_screenshot_action:
        action_items.append(BrowserActionItem(action_type=BrowserActionType.SCREENSHOT))

    # Append inspect action if requested and not explicitly in actions
    has_inspect_action = any(a.action_type == BrowserActionType.INSPECT for a in action_items)
    if inspect_dom and not has_inspect_action:
        action_items.append(BrowserActionItem(action_type=BrowserActionType.INSPECT))

    task = BrowserTask.objects.create(
        browser_session=browser_session,
        task_type=task_type,
        status=BrowserTask.Status.RUNNING,
        target_url=resolved_url,
        input_actions=actions_data or [],
    )

    task_req = BrowserTaskRequest(
        task_id=str(task.id),
        task_type=BrowserTaskType(task_type),
        target_url=resolved_url,
        viewport_width=browser_session.viewport_width,
        viewport_height=browser_session.viewport_height,
        actions=action_items,
    )

    browser_manager = get_browser_manager()
    try:
        result: BrowserTaskResult = browser_manager.run_browser_task(task_req)

        task.status = BrowserTask.Status.COMPLETED if result.success else BrowserTask.Status.FAILED
        task.duration_ms = result.duration_ms
        task.result_summary = f"Page '{result.page_title}' ({result.dom_elements_count} elements)"
        if result.inspection:
            task.dom_inspection = result.inspection.model_dump()
        if not result.success:
            task.error_message = result.error_message or "Browser task encountered an error."
        task.completed_at = timezone.now()
        task.save()

        # Persist action records
        for act_res in result.actions:
            BrowserAction.objects.create(
                task=task,
                action_type=act_res.action_type.value,
                selector=act_res.selector,
                value=act_res.value,
                success=act_res.success,
                error_message=act_res.error_message,
                duration_ms=act_res.duration_ms,
            )

        # Persist screenshot records
        screenshots_dir = (
            WorkspaceManager(str(browser_session.preview_session.project.id)).project_dir
            / ".devforge"
            / "screenshots"
        )
        screenshots_dir.mkdir(parents=True, exist_ok=True)

        for s_idx, sc_data in enumerate(result.screenshots):
            file_name = f"screenshot_{task.id}_{s_idx}.png"
            file_path = screenshots_dir / file_name

            try:
                raw_bytes = base64.b64decode(sc_data.image_base64)
                file_path.write_bytes(raw_bytes)
            except Exception as e:
                logger.warning("Failed to write screenshot file to %s: %s", file_path, e)

            BrowserScreenshot.objects.create(
                browser_session=browser_session,
                task=task,
                caption=sc_data.caption or f"Screenshot #{s_idx + 1}",
                image_base64=sc_data.image_base64,
                file_path=str(file_path),
                width=sc_data.width,
                height=sc_data.height,
            )

        # Persist console logs
        for log_entry in result.console_logs:
            BrowserConsoleLog.objects.create(
                browser_session=browser_session,
                task=task,
                log_type=log_entry.level.value,
                text=log_entry.text,
                location=log_entry.location,
                timestamp=log_entry.timestamp,
            )

        log_audit_event(
            action="BROWSER_TASK_COMPLETED" if result.success else "BROWSER_TASK_FAILED",
            resource_type="BrowserTask",
            resource_id=str(task.id),
            actor=user,
            status="success" if result.success else "failure",
            request=request,
            details={
                "task_type": task_type,
                "target_url": resolved_url,
                "page_title": result.page_title,
                "actions_count": len(result.actions),
                "screenshots_count": len(result.screenshots),
                "logs_count": len(result.console_logs),
            },
        )
        return task

    except SessionConcurrencyError as exc:
        task.status = BrowserTask.Status.FAILED
        task.error_message = str(exc)
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "error_message", "completed_at"])
        raise ValidationError(f"Browser is currently busy: {exc}")
    except Exception as exc:
        task.status = BrowserTask.Status.FAILED
        task.error_message = str(exc)
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "error_message", "completed_at"])
        log_audit_event(
            action="BROWSER_TASK_FAILED",
            resource_type="BrowserTask",
            resource_id=str(task.id),
            actor=user,
            status="failure",
            request=request,
            details={"error": str(exc)},
        )
        raise


def close_browser_session(browser_session: BrowserSession, user, request=None) -> BrowserSession:
    """Closes an active browser session."""
    user_id = getattr(user, "id", user)
    is_authorized = (
        browser_session.user == user
        or getattr(browser_session, "user_id", None) == user_id
        or browser_session.preview_session.project.owner == user
        or getattr(browser_session.preview_session.project, "owner_id", None) == user_id
    )
    if not is_authorized:
        raise PermissionDenied("You do not have permission to close this browser session.")

    browser_session.status = BrowserSession.Status.CLOSED
    browser_session.closed_at = timezone.now()
    browser_session.save(update_fields=["status", "closed_at"])

    log_audit_event(
        action="BROWSER_SESSION_CLOSED",
        resource_type="BrowserSession",
        resource_id=str(browser_session.id),
        actor=user,
        request=request,
        details={"session_id": str(browser_session.id)},
    )
    return browser_session
