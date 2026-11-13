from django.urls import path

from apps.workspace.views import (
    ExecutionDetailView,
    ExecutionListView,
    WorkspaceDetailView,
    WorkspaceFilesView,
)

workspace_urlpatterns = [
    path("<uuid:project_id>/", WorkspaceDetailView.as_view(), name="workspace-detail"),
    path("<uuid:project_id>/files/", WorkspaceFilesView.as_view(), name="workspace-files"),
]

execution_urlpatterns = [
    path("", ExecutionListView.as_view(), name="execution-list"),
    path("<uuid:execution_id>/", ExecutionDetailView.as_view(), name="execution-detail"),
]

