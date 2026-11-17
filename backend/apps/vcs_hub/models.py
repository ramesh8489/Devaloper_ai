"""Django models for DevForge AI Version Control, Checkpoints & Git Auditing."""

from __future__ import annotations

import uuid
from django.conf import settings
from django.db import models
from apps.projects.models import GitRepository, Project

# Re-export for vcs_hub callers
__all__ = [
    "GitBranchSnapshot",
    "GitCheckpoint",
    "GitOperation",
    "GitRepository",
]


class GitCheckpoint(models.Model):
    """Immutable checkpoint milestone created manually or automatically before sensitive operations."""

    class Trigger(models.TextChoices):
        MANUAL = "manual", "Manual User Checkpoint"
        PRE_CODEGEN = "pre_codegen", "Pre-Code Generation"
        PRE_REPAIR = "pre_repair", "Pre-Repair"
        PRE_ROLLBACK = "pre_rollback", "Pre-Rollback Safety Checkpoint"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(GitRepository, on_delete=models.CASCADE, related_name="checkpoints")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="git_checkpoints")
    commit_hash = models.CharField(max_length=64, db_index=True)
    short_hash = models.CharField(max_length=16)
    tag_name = models.CharField(max_length=128, blank=True, default="")
    trigger_reason = models.CharField(max_length=32, choices=Trigger.choices, default=Trigger.MANUAL, db_index=True)
    message = models.TextField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="git_checkpoints",
    )
    associated_id = models.CharField(max_length=128, blank=True, default="", help_text="e.g. Generation or repair ID")
    affected_files = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "-created_at"]),
            models.Index(fields=["repository", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"GitCheckpoint({self.short_hash} [{self.trigger_reason}]: {self.message[:30]})"


class GitOperation(models.Model):
    """Audit record for Git operations (init, commit, checkpoint, rollback)."""

    class OperationType(models.TextChoices):
        INIT = "init", "Repository Initialization"
        COMMIT = "commit", "Commit"
        CHECKPOINT = "checkpoint", "Checkpoint Creation"
        ROLLBACK_PREVIEW = "rollback_preview", "Rollback Preview"
        ROLLBACK_APPLY = "rollback_apply", "Rollback Applied"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(GitRepository, on_delete=models.CASCADE, related_name="operations")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="git_operations")
    operation_type = models.CharField(max_length=32, choices=OperationType.choices)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING, db_index=True)
    details = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="git_operations",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"GitOperation({self.operation_type} [{self.status}])"


class GitBranchSnapshot(models.Model):
    """Snapshot record of branch references in repository."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    repository = models.ForeignKey(GitRepository, on_delete=models.CASCADE, related_name="branch_snapshots")
    name = models.CharField(max_length=128)
    commit_hash = models.CharField(max_length=64)
    is_current = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"GitBranchSnapshot({self.name} -> {self.commit_hash[:8]})"
