import uuid

from django.conf import settings
from django.db import models

from apps.projects.models import Project


class Execution(models.Model):
    """Tracked sandboxed execution request & result for a project."""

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

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="executions")
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="triggered_executions",
    )
    environment = models.CharField(
        max_length=24,
        choices=Environment.choices,
        default=Environment.DOCKER,
    )
    runtime = models.CharField(max_length=64, default="python3")
    entry_file = models.CharField(max_length=500, blank=True, default="")
    command = models.CharField(max_length=500)
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    requires_approval = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_executions",
    )
    container_id = models.CharField(max_length=128, blank=True, default="")
    is_timeout = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default="")
    stdout = models.TextField(blank=True, default="")
    stderr = models.TextField(blank=True, default="")
    exit_code = models.IntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    resource_limits = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"Execution({self.project.name}: {self.command} [{self.status}])"

