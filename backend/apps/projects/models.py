import hashlib
import uuid

from django.conf import settings
from django.db import models


class Project(models.Model):
    """Core user-owned software project managed by DevForge AI."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        COMPLETED = "completed", "Completed"
        ARCHIVED = "archived", "Archived"

    class ProjectType(models.TextChoices):
        FULLSTACK_WEB = "fullstack_web", "Full-Stack Web App"
        API_SERVICE = "api_service", "Backend API Service"
        DESKTOP_APP = "desktop_app", "Desktop Application"
        CLI_TOOL = "cli_tool", "CLI / Automation Tool"
        AI_AGENT_APP = "ai_agent_app", "AI / Agentic Application"

    class WorkspaceMode(models.TextChoices):
        CLOUD = "cloud", "Cloud Workspace"
        LOCAL = "local", "Local Computer Workspace"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
    )
    name = models.CharField(max_length=150, db_index=True)
    slug = models.SlugField(max_length=180)
    description = models.TextField(blank=True, default="")
    project_type = models.CharField(
        max_length=32,
        choices=ProjectType.choices,
        default=ProjectType.FULLSTACK_WEB,
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    workspace_mode = models.CharField(
        max_length=16,
        choices=WorkspaceMode.choices,
        default=WorkspaceMode.CLOUD,
    )
    is_private = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "slug"], name="uniq_project_owner_slug"),
        ]
        indexes = [
            models.Index(fields=["owner", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.owner.username})"


class ProjectConfiguration(models.Model):
    """Stack, execution environment, and AI provider preferences for a Project."""

    class ExecutionEnv(models.TextChoices):
        DOCKER_ISOLATED = "docker_isolated", "Docker Isolated Sandbox"
        CLOUD_SANDBOX = "cloud_sandbox", "Cloud Workspace Sandbox"
        LOCAL_TAURI = "local_tauri", "Local Desktop (Tauri Agent)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name="configuration")
    preferred_frontend = models.CharField(max_length=80, default="React + TypeScript + Vite")
    preferred_backend = models.CharField(max_length=80, default="Django + DRF")
    database_engine = models.CharField(max_length=80, default="PostgreSQL")
    execution_environment = models.CharField(
        max_length=32,
        choices=ExecutionEnv.choices,
        default=ExecutionEnv.DOCKER_ISOLATED,
    )
    ai_provider_preference = models.ForeignKey(
        "ai_hub.AIProvider",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_by_projects",
    )
    ai_model_preference = models.ForeignKey(
        "ai_hub.AIModel",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_by_projects",
    )
    local_directory_path = models.CharField(max_length=512, blank=True, default="")
    docker_cpu_limit = models.FloatField(default=1.0)
    docker_memory_mb = models.PositiveIntegerField(default=512)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Config({self.project.name})"


class ProjectFile(models.Model):
    """Normalized workspace file entry stored for Cloud workspaces or indexed for Local workspaces."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="files")
    path = models.CharField(max_length=512)
    content = models.TextField(blank=True, default="")
    language = models.CharField(max_length=40, default="plaintext")
    size_bytes = models.PositiveIntegerField(default=0)
    checksum_sha256 = models.CharField(max_length=64, blank=True, default="")
    is_directory = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["is_directory", "path"]
        constraints = [
            models.UniqueConstraint(fields=["project", "path"], name="uniq_project_file_path"),
        ]

    def save(self, *args, **kwargs):
        encoded = (self.content or "").encode("utf-8")
        self.size_bytes = 0 if self.is_directory else len(encoded)
        self.checksum_sha256 = "" if self.is_directory else hashlib.sha256(encoded).hexdigest()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.project.slug}:{self.path}"


class Checkpoint(models.Model):
    """Immutable workspace recovery checkpoint before AI/user modifications."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="checkpoints")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_checkpoints",
    )
    label = models.CharField(max_length=160)
    summary = models.TextField(blank=True, default="")
    snapshot_manifest = models.JSONField(default=dict, blank=True)
    git_commit_hash = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class GitRepository(models.Model):
    """Git tracking metadata bound to a Project."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name="git_repository")
    root_path = models.CharField(max_length=500, blank=True, default="")
    is_initialized = models.BooleanField(default=False)
    remote_url = models.CharField(max_length=500, blank=True, default="")
    default_branch = models.CharField(max_length=80, default="main")
    current_branch = models.CharField(max_length=80, default="main")
    last_commit_hash = models.CharField(max_length=64, blank=True, default="")
    is_dirty = models.BooleanField(default=False)
    status_summary = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

