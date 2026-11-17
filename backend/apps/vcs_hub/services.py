"""Services for DevForge AI Version Control & Git Checkpoint Management."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.vcs import (
    CheckpointInfo,
    CheckpointTrigger,
    GitCommitInfo,
    GitDiffEntry,
    GitRepoStatus,
    GitService,
    RollbackPreview,
    RollbackResult,
)
from apps.audit.services import log_audit_event
from apps.projects.models import Project, ProjectFile
from apps.vcs_hub.models import (
    GitBranchSnapshot,
    GitCheckpoint,
    GitOperation,
    GitRepository,
)

logger = logging.getLogger(__name__)

_git_service: GitService | None = None


def get_git_service() -> GitService:
    global _git_service
    if _git_service is None:
        _git_service = GitService()
    return _git_service


def _get_project_workspace_dir(project: Project) -> Path:
    wm = WorkspaceManager(project_id=str(project.id))
    return wm.project_dir


def ensure_git_repository(project: Project, user: Any = None) -> GitRepository:
    """Ensures a Git repository exists on disk and in the database for the given project."""
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    with transaction.atomic():
        repo, created = GitRepository.objects.get_or_create(
            project=project,
            defaults={
                "root_path": str(repo_dir),
                "default_branch": "main",
                "is_initialized": False,
            },
        )

        if not service.is_git_repository(repo_dir) or not repo.is_initialized:
            status = service.init_repository(
                repo_dir,
                initial_message=f"Initial commit for project {project.name}",
            )
            repo.is_initialized = True
            repo.default_branch = status.branch or "main"
            repo.root_path = str(repo_dir)
            repo.save(update_fields=["is_initialized", "default_branch", "root_path", "updated_at"])

            # Record branch snapshot
            if status.head_commit:
                GitBranchSnapshot.objects.update_or_create(
                    repository=repo,
                    name=repo.default_branch,
                    defaults={"commit_hash": status.head_commit, "is_current": True},
                )

            # Record GitOperation
            GitOperation.objects.create(
                repository=repo,
                project=project,
                operation_type=GitOperation.OperationType.INIT,
                status=GitOperation.Status.SUCCEEDED,
                details={"branch": repo.default_branch, "head_commit": status.head_commit},
                initiated_by=user,
                completed_at=timezone.now(),
            )

    return repo


def get_repository_status(project: Project, user: Any = None) -> dict[str, Any]:
    """Returns repository status, branch, staged/unstaged changes, and total commits."""
    repo = ensure_git_repository(project, user)
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    status = service.get_status(repo_dir)
    return status.model_dump()


def get_commit_history(project: Project, user: Any = None, limit: int = 50) -> list[dict[str, Any]]:
    """Retrieves commit history for project repository."""
    ensure_git_repository(project, user)
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    commits = service.get_commit_history(repo_dir, max_count=limit)
    return [c.model_dump() for c in commits]


def get_file_diff(
    project: Project,
    user: Any = None,
    file_path: str | None = None,
    commit_a: str | None = None,
    commit_b: str | None = None,
) -> list[dict[str, Any]]:
    """Computes file-level unified diffs for working tree or between commits."""
    ensure_git_repository(project, user)
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    diffs = service.get_diff(repo_dir, file_path=file_path, commit_a=commit_a, commit_b=commit_b)
    return [d.model_dump() for d in diffs]


def create_project_checkpoint(
    project: Project,
    user: Any,
    trigger_reason: str,
    message: str,
    associated_id: str | None = None,
) -> GitCheckpoint:
    """
    Creates a new Git checkpoint milestone, saves GitCheckpoint entity,
    and logs audit history.
    """
    repo = ensure_git_repository(project, user)
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    try:
        trigger_enum = CheckpointTrigger(trigger_reason)
    except ValueError:
        trigger_enum = CheckpointTrigger.MANUAL

    info = service.create_checkpoint(
        repo_dir,
        project_id=str(project.id),
        trigger_reason=trigger_enum,
        message=message,
        user_id=str(user.id if user else "system"),
        associated_id=associated_id,
    )

    with transaction.atomic():
        checkpoint = GitCheckpoint.objects.create(
            repository=repo,
            project=project,
            commit_hash=info.commit_hash,
            short_hash=info.short_hash,
            tag_name=info.tag_name,
            trigger_reason=info.trigger_reason.value,
            message=info.message,
            user=user if getattr(user, "is_authenticated", False) else None,
            associated_id=associated_id or "",
            affected_files=info.affected_files,
        )

        GitOperation.objects.create(
            repository=repo,
            project=project,
            operation_type=GitOperation.OperationType.CHECKPOINT,
            status=GitOperation.Status.SUCCEEDED,
            details={
                "checkpoint_id": str(checkpoint.id),
                "commit_hash": checkpoint.commit_hash,
                "trigger_reason": checkpoint.trigger_reason,
                "message": checkpoint.message,
            },
            initiated_by=user if getattr(user, "is_authenticated", False) else None,
            completed_at=timezone.now(),
        )

    log_audit_event(
        actor=user if getattr(user, "is_authenticated", False) else None,
        action="checkpoint_create",
        resource_type="project",
        resource_id=str(project.id),
        details={
            "checkpoint_id": str(checkpoint.id),
            "commit_hash": checkpoint.commit_hash,
            "trigger_reason": checkpoint.trigger_reason,
        },
    )

    return checkpoint


def preview_project_rollback(project: Project, user: Any, checkpoint_id: str) -> dict[str, Any]:
    """Generates preview analysis of rolling back to the specified checkpoint."""
    ensure_git_repository(project, user)
    checkpoint = get_object_or_404(GitCheckpoint, id=checkpoint_id, project=project)
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    preview = service.preview_rollback(
        repo_dir,
        target_commit=checkpoint.commit_hash,
        target_checkpoint_id=str(checkpoint.id),
    )

    GitOperation.objects.create(
        repository=checkpoint.repository,
        project=project,
        operation_type=GitOperation.OperationType.ROLLBACK_PREVIEW,
        status=GitOperation.Status.SUCCEEDED,
        details={
            "target_checkpoint_id": str(checkpoint.id),
            "target_commit": checkpoint.commit_hash,
            "safe_to_rollback": preview.safe_to_rollback,
            "affected_files": preview.affected_files,
        },
        initiated_by=user if getattr(user, "is_authenticated", False) else None,
        completed_at=timezone.now(),
    )

    return preview.model_dump()


def approve_and_apply_rollback(
    project: Project,
    user: Any,
    checkpoint_id: str,
    confirmation_text: str = "",
) -> dict[str, Any]:
    """
    Applies an approved rollback:
    1. Validates explicit confirmation ("CONFIRM").
    2. Runs safe rollback (creates automatic pre-rollback safety checkpoint first).
    3. Restores file tree to target commit via additive commit.
    4. Syncs database ProjectFile models to reflect restored workspace state.
    """
    clean_confirm = confirmation_text.strip().upper()
    if clean_confirm not in ("CONFIRM", "YES", "APPROVED"):
        raise ValidationError({"confirmation": "Explicit confirmation ('CONFIRM') is required to proceed with rollback."})

    repo = ensure_git_repository(project, user)
    checkpoint = get_object_or_404(GitCheckpoint, id=checkpoint_id, project=project)
    repo_dir = _get_project_workspace_dir(project)
    service = get_git_service()

    op = GitOperation.objects.create(
        repository=repo,
        project=project,
        operation_type=GitOperation.OperationType.ROLLBACK_APPLY,
        status=GitOperation.Status.RUNNING,
        details={
            "target_checkpoint_id": str(checkpoint.id),
            "target_commit": checkpoint.commit_hash,
        },
        initiated_by=user if getattr(user, "is_authenticated", False) else None,
    )

    try:
        res = service.safe_rollback(
            repo_dir,
            project_id=str(project.id),
            target_commit=checkpoint.commit_hash,
            user_id=str(user.id if user else "system"),
            target_checkpoint_id=str(checkpoint.id),
        )

        with transaction.atomic():
            # Create a checkpoint entity for the post-rollback commit
            post_rollback_cp = GitCheckpoint.objects.create(
                repository=repo,
                project=project,
                commit_hash=res.new_commit,
                short_hash=res.new_commit[:8],
                tag_name=f"rollback-to-{checkpoint.short_hash}",
                trigger_reason=GitCheckpoint.Trigger.MANUAL,
                message=f"Rollback to checkpoint {checkpoint.short_hash} ({checkpoint.message[:30]})",
                user=user if getattr(user, "is_authenticated", False) else None,
                associated_id=str(checkpoint.id),
                affected_files=res.affected_files,
            )

            # Sync ProjectFile models with workspace files
            wm = WorkspaceManager(project_id=str(project.id))
            scanned_files = wm.list_files()
            active_paths = set()
            for f in scanned_files:
                active_paths.add(f.path)
                content = wm.read_file(f.path)
                ProjectFile.objects.update_or_create(
                    project=project,
                    path=f.path,
                    defaults={
                        "content": content,
                        "language": getattr(f, "language", "plaintext"),
                        "is_directory": False,
                    },
                )
            # Remove deleted files from ProjectFile
            ProjectFile.objects.filter(project=project).exclude(path__in=active_paths).delete()

            op.status = GitOperation.Status.SUCCEEDED
            op.completed_at = timezone.now()
            op.details["new_commit"] = res.new_commit
            op.details["safety_checkpoint_id"] = res.safety_checkpoint_id
            op.save(update_fields=["status", "completed_at", "details"])

        log_audit_event(
            actor=user if getattr(user, "is_authenticated", False) else None,
            action="rollback_apply",
            resource_type="project",
            resource_id=str(project.id),
            details={
                "target_checkpoint_id": str(checkpoint.id),
                "target_commit": checkpoint.commit_hash,
                "new_commit": res.new_commit,
                "safety_checkpoint_id": res.safety_checkpoint_id,
            },
        )

        return {
            "success": True,
            "target_commit": res.target_commit,
            "new_commit": res.new_commit,
            "safety_checkpoint_id": res.safety_checkpoint_id,
            "new_checkpoint_id": str(post_rollback_cp.id),
            "affected_files": res.affected_files,
            "message": res.message,
        }

    except Exception as exc:
        op.status = GitOperation.Status.FAILED
        op.error_message = str(exc)
        op.completed_at = timezone.now()
        op.save(update_fields=["status", "error_message", "completed_at"])
        logger.error("Rollback failed for project %s: %s", project.id, exc, exc_info=True)
        raise
