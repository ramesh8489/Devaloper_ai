"""API Views for Phase 7 Application Launch, Live Preview & Browser Automation."""

from __future__ import annotations

import logging
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.preview_hub.models import (
    BrowserConsoleLog,
    BrowserScreenshot,
    BrowserSession,
    BrowserTask,
    PreviewSession,
)
from apps.preview_hub.serializers import (
    BrowserConsoleLogSerializer,
    BrowserScreenshotSerializer,
    BrowserSessionSerializer,
    BrowserTaskSerializer,
    CreateBrowserSessionRequestSerializer,
    CreateBrowserTaskRequestSerializer,
    LaunchPreviewRequestSerializer,
    PreviewSessionSerializer,
)
from apps.preview_hub.services import (
    close_browser_session,
    create_browser_session,
    detect_project_app,
    get_preview_logs,
    launch_project_preview,
    run_browser_task,
    stop_project_preview,
)
from apps.projects.models import Project
from config.responses import api_error, api_success

logger = logging.getLogger(__name__)


class PreviewLaunchView(APIView):
    """Launches an application inside an isolated Docker container."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LaunchPreviewRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        project = get_object_or_404(Project, id=data["project_id"], owner=request.user)

        try:
            session = launch_project_preview(
                project=project,
                user=request.user,
                entry_file=data.get("entry_file", ""),
                command=data.get("command", []),
                port=data.get("port"),
                timeout_seconds=data.get("timeout_seconds", 10),
                request=request,
            )
            return api_success(
                PreviewSessionSerializer(session).data,
                message="Application preview launched successfully.",
                status_code=status.HTTP_201_CREATED,
            )
        except Exception as exc:
            logger.error("Failed to launch preview for project %s: %s", project.id, exc, exc_info=True)
            return api_error(
                code="preview_launch_failed",
                message=f"Preview launch failed: {exc}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )


class PreviewSessionListView(APIView):
    """Lists preview sessions for a project."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        project_id = request.query_params.get("project_id")
        if not project_id:
            return api_error(
                code="missing_parameter",
                message="Query parameter 'project_id' is required.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        project = get_object_or_404(Project, id=project_id, owner=request.user)
        sessions = PreviewSession.objects.filter(project=project).order_by("-started_at")
        return api_success(PreviewSessionSerializer(sessions, many=True).data)


class PreviewSessionDetailView(APIView):
    """Retrieves status and configuration of a preview session."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(
            PreviewSession,
            id=session_id,
            project__owner=request.user,
        )
        return api_success(PreviewSessionSerializer(session).data)


class PreviewStopView(APIView):
    """Stops an active application preview container."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(
            PreviewSession,
            id=session_id,
            project__owner=request.user,
        )
        try:
            stopped_session = stop_project_preview(session, user=request.user, request=request)
            return api_success(
                PreviewSessionSerializer(stopped_session).data,
                message="Preview session stopped.",
            )
        except Exception as exc:
            return api_error(
                code="preview_stop_failed",
                message=f"Failed to stop preview: {exc}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )


class PreviewLogsView(APIView):
    """Retrieves execution logs from preview container."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(
            PreviewSession,
            id=session_id,
            project__owner=request.user,
        )
        tail = int(request.query_params.get("tail", 200))
        logs = get_preview_logs(session, user=request.user, tail=tail)
        return api_success({"session_id": str(session.id), "logs": logs, "tail": tail})


class DetectAppView(APIView):
    """Detects application runtime and entry command from project files."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        project_id = request.data.get("project_id")
        if not project_id:
            return api_error(
                code="missing_field",
                message="Field 'project_id' is required.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        project = get_object_or_404(Project, id=project_id, owner=request.user)
        detection = detect_project_app(project=project, user=request.user, request=request)
        return api_success(detection, message="Application detected successfully.")


class BrowserSessionListCreateView(APIView):
    """Creates a browser session or lists active browser sessions."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CreateBrowserSessionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        preview_session = get_object_or_404(
            PreviewSession,
            id=data["preview_session_id"],
            project__owner=request.user,
        )

        try:
            b_session = create_browser_session(
                preview_session=preview_session,
                user=request.user,
                viewport_width=data.get("viewport_width", 1280),
                viewport_height=data.get("viewport_height", 720),
                user_agent=data.get("user_agent", ""),
                request=request,
            )
            return api_success(
                BrowserSessionSerializer(b_session).data,
                message="Browser session initialized.",
                status_code=status.HTTP_201_CREATED,
            )
        except Exception as exc:
            return api_error(
                code="browser_session_creation_failed",
                message=f"Failed to create browser session: {exc}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    def get(self, request):
        preview_session_id = request.query_params.get("preview_session_id")
        qs = BrowserSession.objects.filter(user=request.user)
        if preview_session_id:
            qs = qs.filter(preview_session_id=preview_session_id)
        sessions = qs.order_by("-created_at")
        return api_success(BrowserSessionSerializer(sessions, many=True).data)


class BrowserSessionDetailView(APIView):
    """Retrieves browser session details."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(BrowserSession, id=session_id, user=request.user)
        return api_success(BrowserSessionSerializer(session).data)


class BrowserSessionCloseView(APIView):
    """Closes an active browser session."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(BrowserSession, id=session_id, user=request.user)
        closed = close_browser_session(session, user=request.user, request=request)
        return api_success(BrowserSessionSerializer(closed).data, message="Browser session closed.")


class BrowserTaskCreateView(APIView):
    """Executes a browser automation task (navigate, inspect, screenshot, UI test)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(BrowserSession, id=session_id, user=request.user)
        serializer = CreateBrowserTaskRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            task = run_browser_task(
                browser_session=session,
                task_type=data["task_type"],
                target_url=data.get("target_url", ""),
                actions_data=data.get("actions", []),
                capture_screenshot=data.get("capture_screenshot", True),
                inspect_dom=data.get("inspect_dom", True),
                user=request.user,
                request=request,
            )
            return api_success(
                BrowserTaskSerializer(task).data,
                message="Browser task executed successfully.",
                status_code=status.HTTP_201_CREATED,
            )
        except Exception as exc:
            logger.error("Browser task execution failed: %s", exc, exc_info=True)
            return api_error(
                code="browser_task_failed",
                message=f"Browser task execution failed: {exc}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )


class BrowserTaskListView(APIView):
    """Lists browser tasks for a browser session."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(BrowserSession, id=session_id, user=request.user)
        tasks = BrowserTask.objects.filter(browser_session=session).order_by("-created_at")
        return api_success(BrowserTaskSerializer(tasks, many=True).data)


class BrowserScreenshotsListView(APIView):
    """Lists screenshots captured during a browser session."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(BrowserSession, id=session_id, user=request.user)
        screenshots = BrowserScreenshot.objects.filter(browser_session=session).order_by("-created_at")
        return api_success(BrowserScreenshotSerializer(screenshots, many=True).data)


class BrowserLogsListView(APIView):
    """Lists console and network error logs recorded during a browser session."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(BrowserSession, id=session_id, user=request.user)
        logs = BrowserConsoleLog.objects.filter(browser_session=session).order_by("created_at")
        return api_success(BrowserConsoleLogSerializer(logs, many=True).data)
