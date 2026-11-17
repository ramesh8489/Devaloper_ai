"""REST API Views for DevForge AI Version Control & Checkpoint Subsystem."""

from __future__ import annotations

import logging
from uuid import UUID

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.projects.models import Project
from apps.vcs_hub.models import GitCheckpoint, GitOperation, GitRepository
from apps.vcs_hub.serializers import (
    CreateCheckpointRequestSerializer,
    GitCheckpointSerializer,
    GitOperationSerializer,
    GitRepositorySerializer,
    RollbackApplyRequestSerializer,
    RollbackPreviewRequestSerializer,
)
from apps.vcs_hub.services import (
    approve_and_apply_rollback,
    create_project_checkpoint,
    ensure_git_repository,
    get_commit_history,
    get_file_diff,
    get_repository_status,
    preview_project_rollback,
)
from config.responses import api_error, api_success

logger = logging.getLogger(__name__)


def _get_project_with_ownership_check(project_id: UUID | str, user) -> Project:
    """Verifies that project exists and is owned by the authenticated user."""
    return get_object_or_404(Project, id=project_id, owner=user)


class RepoStatusView(APIView):
    """Returns repository status, branch, clean status, and staged/unstaged changes."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        try:
            status_data = get_repository_status(project, request.user)
            return api_success(status_data)
        except Exception as exc:
            logger.error("Error retrieving git status for project %s: %s", project_id, exc, exc_info=True)
            return api_error(code="VCS_STATUS_ERROR", message=str(exc), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


class RepoInitView(APIView):
    """Initializes a Git repository for a project if not already initialized."""

    permission_classes = [IsAuthenticated]

    def post(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        try:
            repo = ensure_git_repository(project, request.user)
            serializer = GitRepositorySerializer(repo)
            return api_success(serializer.data, status_code=status.HTTP_201_CREATED)
        except Exception as exc:
            logger.error("Error initializing git repository for project %s: %s", project_id, exc, exc_info=True)
            return api_error(code="VCS_INIT_ERROR", message=str(exc), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CommitHistoryView(APIView):
    """Returns commit history list from HEAD backwards."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        try:
            limit = int(request.query_params.get("limit", 50))
            commits = get_commit_history(project, request.user, limit=limit)
            return api_success(commits)
        except Exception as exc:
            logger.error("Error retrieving commits for project %s: %s", project_id, exc, exc_info=True)
            return api_error(code="VCS_HISTORY_ERROR", message=str(exc), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


class FileDiffView(APIView):
    """Computes file-level diffs for working tree or between commits."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        file_path = request.query_params.get("path")
        commit_a = request.query_params.get("commit_a")
        commit_b = request.query_params.get("commit_b")

        try:
            diffs = get_file_diff(
                project,
                request.user,
                file_path=file_path,
                commit_a=commit_a,
                commit_b=commit_b,
            )
            return api_success(diffs)
        except Exception as exc:
            logger.error("Error computing diff for project %s: %s", project_id, exc, exc_info=True)
            return api_error(code="VCS_DIFF_ERROR", message=str(exc), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CheckpointListCreateView(APIView):
    """Lists existing checkpoints or creates a new checkpoint milestone."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        checkpoints = GitCheckpoint.objects.filter(project=project).order_by("-created_at")
        serializer = GitCheckpointSerializer(checkpoints, many=True)
        return api_success(serializer.data)

    def post(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        req_serializer = CreateCheckpointRequestSerializer(data=request.data)
        if not req_serializer.is_valid():
            return api_error(
                code="INVALID_CHECKPOINT_DATA",
                message="Validation failed for checkpoint payload.",
                details=req_serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        data = req_serializer.validated_data
        try:
            checkpoint = create_project_checkpoint(
                project=project,
                user=request.user,
                trigger_reason=data.get("trigger_reason", "manual"),
                message=data["message"],
                associated_id=data.get("associated_id", ""),
            )
            return api_success(GitCheckpointSerializer(checkpoint).data, status_code=status.HTTP_201_CREATED)
        except Exception as exc:
            logger.error("Failed to create checkpoint for project %s: %s", project_id, exc, exc_info=True)
            return api_error(code="CHECKPOINT_CREATION_FAILED", message=str(exc), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


class CheckpointDetailView(APIView):
    """Retrieves single checkpoint details."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id, checkpoint_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        checkpoint = get_object_or_404(GitCheckpoint, id=checkpoint_id, project=project)
        return api_success(GitCheckpointSerializer(checkpoint).data)


class RollbackPreviewView(APIView):
    """Generates pre-flight rollback analysis."""

    permission_classes = [IsAuthenticated]

    def post(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        req_serializer = RollbackPreviewRequestSerializer(data=request.data)
        if not req_serializer.is_valid():
            return api_error(
                code="INVALID_ROLLBACK_PREVIEW_DATA",
                message="Valid checkpoint_id is required.",
                details=req_serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        checkpoint_id = req_serializer.validated_data["checkpoint_id"]
        try:
            preview = preview_project_rollback(project, request.user, str(checkpoint_id))
            return api_success(preview)
        except Exception as exc:
            logger.error("Error generating rollback preview for %s: %s", project_id, exc, exc_info=True)
            return api_error(code="ROLLBACK_PREVIEW_FAILED", message=str(exc), status_code=status.HTTP_400_BAD_REQUEST)


class RollbackApplyView(APIView):
    """Executes safe rollback with explicit user confirmation."""

    permission_classes = [IsAuthenticated]

    def post(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        req_serializer = RollbackApplyRequestSerializer(data=request.data)
        if not req_serializer.is_valid():
            return api_error(
                code="INVALID_ROLLBACK_DATA",
                message="Valid checkpoint_id and confirmation are required.",
                details=req_serializer.errors,
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        data = req_serializer.validated_data
        try:
            result = approve_and_apply_rollback(
                project=project,
                user=request.user,
                checkpoint_id=str(data["checkpoint_id"]),
                confirmation_text=data["confirmation"],
            )
            return api_success(result)
        except Exception as exc:
            logger.error("Error applying rollback for project %s: %s", project_id, exc, exc_info=True)
            return api_error(code="ROLLBACK_APPLY_FAILED", message=str(exc), status_code=status.HTTP_400_BAD_REQUEST)


class OperationListView(APIView):
    """Lists Git operation audit history."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = _get_project_with_ownership_check(project_id, request.user)
        operations = GitOperation.objects.filter(project=project).order_by("-created_at")[:100]
        return api_success(GitOperationSerializer(operations, many=True).data)
