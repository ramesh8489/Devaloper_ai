import uuid
from typing import Any

from django.conf import settings
from django.db import models

from apps.projects.models import Project


class Execution(models.Model):
    """Tracked sandboxed execution request & result for a project."""

    objects = models.Manager()

    class Environment(models.TextChoices):
        DOCKER = "docker", "Docker Isolated Sandbox"
        LOCAL_SANDBOX = "local_sandbox", "Local Tauri Agent Sandbox"
        PREVIEW = "preview", "Live Preview"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Approval"
        APPROVED = "approved", "Approved"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        TIMEOUT = "timeout", "Timed Out"
        BLOCKED = "blocked", "Blocked by Policy"

    id: Any = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project: Any = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="executions")
    triggered_by: Any = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="triggered_executions",
    )
    environment: Any = models.CharField(
        max_length=24,
        choices=Environment.choices,
        default=Environment.DOCKER,
    )
    runtime: Any = models.CharField(max_length=64, default="python3")
    entry_file: Any = models.CharField(max_length=500, blank=True, default="")
    command: Any = models.CharField(max_length=500)
    status: Any = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    requires_approval: Any = models.BooleanField(default=False)
    approved_by: Any = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_executions",
    )
    container_id: Any = models.CharField(max_length=128, blank=True, default="")
    is_timeout: Any = models.BooleanField(default=False)
    error_message: Any = models.TextField(blank=True, default="")
    stdout: Any = models.TextField(blank=True, default="")
    stderr: Any = models.TextField(blank=True, default="")
    exit_code: Any = models.IntegerField(null=True, blank=True)
    duration_ms: Any = models.PositiveIntegerField(null=True, blank=True)
    resource_limits: Any = models.JSONField(default=dict, blank=True)
    started_at: Any = models.DateTimeField(null=True, blank=True)
    completed_at: Any = models.DateTimeField(null=True, blank=True)
    created_at: Any = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at: Any = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"Execution({self.project.name}: {self.command} [{self.status}])"

