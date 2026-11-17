"""Django models for Phase 7: Application Launch, Live Preview & Browser Automation."""

import uuid
from django.conf import settings
from django.db import models


class PreviewSession(models.Model):
    """Represents a Docker-isolated running application preview."""

    class Status(models.TextChoices):
        STARTING = "starting", "Starting"
        RUNNING = "running", "Running"
        STOPPED = "stopped", "Stopped"
        FAILED = "failed", "Failed"
        TIMEOUT = "timeout", "Timeout"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="preview_sessions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preview_sessions",
    )
    container_id = models.CharField(max_length=64, blank=True, default="")
    container_name = models.CharField(max_length=128, blank=True, default="")
    host_port = models.IntegerField(db_index=True)
    container_port = models.IntegerField(default=8000)
    preview_url = models.CharField(max_length=255)
    runtime = models.CharField(max_length=32, default="python3")
    entry_file = models.CharField(max_length=255, blank=True, default="")
    command = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.STARTING,
        db_index=True,
    )
    is_healthy = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True, db_index=True)
    stopped_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"PreviewSession({self.project.name} on {self.preview_url} [{self.status}])"


class BrowserSession(models.Model):
    """Represents an active or historical automated browser inspection session."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"
        TIMED_OUT = "timed_out", "Timed Out"
        ERROR = "error", "Error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    preview_session = models.ForeignKey(
        PreviewSession,
        on_delete=models.CASCADE,
        related_name="browser_sessions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="browser_sessions",
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )
    viewport_width = models.IntegerField(default=1280)
    viewport_height = models.IntegerField(default=720)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"BrowserSession({self.id} for {self.preview_session.preview_url} [{self.status}])"


class BrowserTask(models.Model):
    """Represents a unit of browser automation work (navigation, test flow, inspection, screenshot)."""

    class TaskType(models.TextChoices):
        NAVIGATE_PAGE = "navigate_page", "Navigate Page"
        INSPECT_PAGE = "inspect_page", "Inspect Page"
        INTERACTION_FLOW = "interaction_flow", "Interaction Flow"
        CAPTURE_SCREENSHOT = "capture_screenshot", "Capture Screenshot"
        FULL_UI_TEST = "full_ui_test", "Full UI Test"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"
        TIMEOUT = "timeout", "Timeout"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    browser_session = models.ForeignKey(
        BrowserSession,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    task_type = models.CharField(
        max_length=32,
        choices=TaskType.choices,
        default=TaskType.FULL_UI_TEST,
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    target_url = models.CharField(max_length=255, blank=True, default="")
    input_actions = models.JSONField(default=list, blank=True)
    result_summary = models.TextField(blank=True, default="")
    dom_inspection = models.JSONField(null=True, blank=True)
    duration_ms = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"BrowserTask({self.task_type}: {self.target_url} [{self.status}])"


class BrowserAction(models.Model):
    """Records an individual interaction step within a browser task."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(
        BrowserTask,
        on_delete=models.CASCADE,
        related_name="actions",
    )
    action_type = models.CharField(max_length=32)
    selector = models.CharField(max_length=255, blank=True, default="")
    value = models.TextField(blank=True, default="")
    success = models.BooleanField(default=False)
    error_message = models.TextField(blank=True, default="")
    duration_ms = models.IntegerField(default=0)
    executed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["executed_at"]

    def __str__(self) -> str:
        return f"BrowserAction({self.action_type} '{self.selector}' -> {'OK' if self.success else 'FAIL'})"


class BrowserScreenshot(models.Model):
    """Stores visual page captures from browser automation tasks."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    browser_session = models.ForeignKey(
        BrowserSession,
        on_delete=models.CASCADE,
        related_name="screenshots",
    )
    task = models.ForeignKey(
        BrowserTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="screenshots",
    )
    caption = models.CharField(max_length=255, blank=True, default="")
    image_base64 = models.TextField(blank=True, default="")
    file_path = models.CharField(max_length=500, blank=True, default="")
    width = models.IntegerField(default=1280)
    height = models.IntegerField(default=720)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Screenshot({self.caption} [{self.width}x{self.height}])"


class BrowserConsoleLog(models.Model):
    """Captured console error, warning, log, or failed network request from browser session."""

    class LogType(models.TextChoices):
        LOG = "log", "Log"
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        ERROR = "error", "Error"
        NETWORK_ERROR = "network_error", "Network Error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    browser_session = models.ForeignKey(
        BrowserSession,
        on_delete=models.CASCADE,
        related_name="logs",
    )
    task = models.ForeignKey(
        BrowserTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs",
    )
    log_type = models.CharField(
        max_length=32,
        choices=LogType.choices,
        default=LogType.LOG,
        db_index=True,
    )
    text = models.TextField()
    location = models.CharField(max_length=255, blank=True, default="")
    timestamp = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"ConsoleLog([{self.log_type}] {self.text[:50]})"

