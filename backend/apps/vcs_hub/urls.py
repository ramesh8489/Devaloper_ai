"""URL patterns for DevForge AI Version Control & Checkpoint Subsystem."""

from __future__ import annotations

from django.urls import path
from apps.vcs_hub.views import (
    CheckpointDetailView,
    CheckpointListCreateView,
    CommitHistoryView,
    FileDiffView,
    OperationListView,
    RepoInitView,
    RepoStatusView,
    RollbackApplyView,
    RollbackPreviewView,
)

vcs_urlpatterns = [
    path("<uuid:project_id>/status/", RepoStatusView.as_view(), name="vcs-repo-status"),
    path("<uuid:project_id>/init/", RepoInitView.as_view(), name="vcs-repo-init"),
    path("<uuid:project_id>/commits/", CommitHistoryView.as_view(), name="vcs-commit-history"),
    path("<uuid:project_id>/diff/", FileDiffView.as_view(), name="vcs-file-diff"),
    path("<uuid:project_id>/checkpoints/", CheckpointListCreateView.as_view(), name="vcs-checkpoint-list-create"),
    path("<uuid:project_id>/checkpoints/<uuid:checkpoint_id>/", CheckpointDetailView.as_view(), name="vcs-checkpoint-detail"),
    path("<uuid:project_id>/rollback/preview/", RollbackPreviewView.as_view(), name="vcs-rollback-preview"),
    path("<uuid:project_id>/rollback/apply/", RollbackApplyView.as_view(), name="vcs-rollback-apply"),
    path("<uuid:project_id>/operations/", OperationListView.as_view(), name="vcs-operations-list"),
]

