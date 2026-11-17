"""URL Routing for Phase 7 Preview Management and Browser Automation APIs."""

from django.urls import path

from apps.preview_hub.views import (
    BrowserLogsListView,
    BrowserScreenshotsListView,
    BrowserSessionCloseView,
    BrowserSessionDetailView,
    BrowserSessionListCreateView,
    BrowserTaskCreateView,
    BrowserTaskListView,
    DetectAppView,
    PreviewLaunchView,
    PreviewLogsView,
    PreviewSessionDetailView,
    PreviewSessionListView,
    PreviewStopView,
)

preview_urlpatterns = [
    path("launch/", PreviewLaunchView.as_view(), name="preview-launch"),
    path("", PreviewSessionListView.as_view(), name="preview-list"),
    path("<uuid:session_id>/status/", PreviewSessionDetailView.as_view(), name="preview-status"),
    path("<uuid:session_id>/stop/", PreviewStopView.as_view(), name="preview-stop"),
    path("<uuid:session_id>/logs/", PreviewLogsView.as_view(), name="preview-logs"),
    path("detect/", DetectAppView.as_view(), name="preview-detect"),
]

browser_urlpatterns = [
    path("sessions/", BrowserSessionListCreateView.as_view(), name="browser-sessions-list-create"),
    path("sessions/<uuid:session_id>/", BrowserSessionDetailView.as_view(), name="browser-session-detail"),
    path("sessions/<uuid:session_id>/close/", BrowserSessionCloseView.as_view(), name="browser-session-close"),
    path("sessions/<uuid:session_id>/tasks/", BrowserTaskCreateView.as_view(), name="browser-task-create"),
    path("sessions/<uuid:session_id>/tasks/list/", BrowserTaskListView.as_view(), name="browser-task-list"),
    path("sessions/<uuid:session_id>/screenshots/", BrowserScreenshotsListView.as_view(), name="browser-screenshots-list"),
    path("sessions/<uuid:session_id>/logs/", BrowserLogsListView.as_view(), name="browser-logs-list"),
]

urlpatterns = preview_urlpatterns + browser_urlpatterns

