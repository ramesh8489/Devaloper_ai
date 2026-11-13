from django.urls import path

from apps.workspace.views import (
    DockerStatusView,
    ExecutionCancelView,
    ExecutionCleanupView,
    ExecutionDetailView,
    ExecutionListView,
    RuntimeListView,
    WorkspaceDetailView,
    WorkspaceFilesView,
)

workspace_urlpatterns = [
    path("<uuid:project_id>/", WorkspaceDetailView.as_view(), name="workspace-detail"),
    path("<uuid:project_id>/files/", WorkspaceFilesView.as_view(), name="workspace-files"),
]

execution_urlpatterns = [
    path("", ExecutionListView.as_view(), name="execution-list"),
    path("docker/status/", DockerStatusView.as_view(), name="execution-docker-status"),
    path("runtimes/", RuntimeListView.as_view(), name="execution-runtimes"),
    path("cleanup/", ExecutionCleanupView.as_view(), name="execution-cleanup"),
    path("<uuid:execution_id>/", ExecutionDetailView.as_view(), name="execution-detail"),
    path("<uuid:execution_id>/cancel/", ExecutionCancelView.as_view(), name="execution-cancel"),
]
