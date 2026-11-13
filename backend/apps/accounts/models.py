import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Primary DevForge AI user account with UUID identity and platform role."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        DEVELOPER = "developer", "Developer"
        VIEWER = "viewer", "Viewer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, db_index=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.DEVELOPER,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    REQUIRED_FIELDS = ["email"]

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.username} <{self.email}>"


class UserProfile(models.Model):
    """Extended developer workspace & privacy preferences."""

    class WorkspaceMode(models.TextChoices):
        CLOUD = "cloud", "Cloud Workspace"
        LOCAL = "local", "Local Computer Workspace"

    class AIExecutionMode(models.TextChoices):
        LOCAL_ONLY = "local_only", "Local Only (Ollama)"
        CLOUD_ONLY = "cloud_only", "Cloud Only"
        HYBRID = "hybrid", "Hybrid"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=120, blank=True, default="")
    bio = models.TextField(blank=True, default="")
    organization = models.CharField(max_length=120, blank=True, default="")
    preferred_theme = models.CharField(max_length=32, default="dark")
    default_workspace_mode = models.CharField(
        max_length=16,
        choices=WorkspaceMode.choices,
        default=WorkspaceMode.CLOUD,
    )
    ai_execution_mode = models.CharField(
        max_length=20,
        choices=AIExecutionMode.choices,
        default=AIExecutionMode.LOCAL_ONLY,
    )
    approved_local_root = models.CharField(max_length=512, blank=True, default="")
    cloud_ai_consent_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Profile({self.user.username})"

