import uuid

from django.conf import settings
from django.db import models

from apps.ai_hub.crypto import decrypt_secret, encrypt_secret


class AIProvider(models.Model):
    """Configured local (Ollama) or cloud LLM provider owned by a user."""

    class ProviderType(models.TextChoices):
        OLLAMA = "ollama", "Ollama (Local)"
        OPENAI_COMPATIBLE = "openai_compatible", "OpenAI-Compatible Cloud"
        ANTHROPIC = "anthropic", "Anthropic Cloud"
        GEMINI = "gemini", "Google Gemini Cloud"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_providers",
    )
    name = models.CharField(max_length=120)
    provider_type = models.CharField(
        max_length=32,
        choices=ProviderType.choices,
        default=ProviderType.OLLAMA,
        db_index=True,
    )
    base_url = models.CharField(max_length=500, blank=True, default="http://localhost:11434")
    encrypted_api_key = models.TextField(blank=True, default="")
    is_local = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True, db_index=True)
    cloud_code_consent = models.BooleanField(
        default=False,
        help_text="Explicit user consent allowing private project code to be sent to this cloud provider.",
    )
    timeout_seconds = models.PositiveIntegerField(default=30)
    max_retries = models.PositiveSmallIntegerField(default=2)
    last_health_status = models.CharField(max_length=32, default="unchecked")
    last_health_detail = models.TextField(blank=True, default="")
    last_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_local", "name"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="uniq_provider_owner_name"),
        ]

    def set_api_key(self, raw_key: str) -> None:
        self.encrypted_api_key = encrypt_secret(raw_key.strip()) if raw_key else ""

    def get_api_key(self) -> str:
        return decrypt_secret(self.encrypted_api_key)

    @property
    def has_api_key(self) -> bool:
        return bool(self.encrypted_api_key)

    def __str__(self) -> str:
        return f"{self.name} ({self.provider_type})"


class AIModel(models.Model):
    """Model exposed by an AIProvider."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    provider = models.ForeignKey(AIProvider, on_delete=models.CASCADE, related_name="models")
    model_id = models.CharField(max_length=160, db_index=True)
    display_name = models.CharField(max_length=160)
    context_window = models.PositiveIntegerField(default=8192)
    supports_tools = models.BooleanField(default=False)
    is_default = models.BooleanField(default=False)
    is_available = models.BooleanField(default=False)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name"]
        constraints = [
            models.UniqueConstraint(fields=["provider", "model_id"], name="uniq_provider_model"),
        ]

    def __str__(self) -> str:
        return f"{self.display_name} [{self.provider.name}]"


class Agent(models.Model):
    """Registered DevForge AI specialized agent definition."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agent_key = models.CharField(max_length=80, unique=True, db_index=True)
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=80, db_index=True)
    description = models.TextField()
    allowed_tools = models.JSONField(default=list)
    permission_config = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.agent_key})"


class AgentTask(models.Model):
    """Task assigned to a specialized agent within a user's project."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        AWAITING_APPROVAL = "awaiting_approval", "Awaiting Approval"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        NOT_IMPLEMENTED = "not_implemented_phase_3", "Scheduled for Phase 3"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="agent_tasks")
    agent = models.ForeignKey(Agent, on_delete=models.PROTECT, related_name="tasks")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assigned_agent_tasks",
    )
    title = models.CharField(max_length=200)
    instructions = models.TextField()
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.QUEUED, db_index=True)
    input_context = models.JSONField(default=dict, blank=True)
    output_summary = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.agent.name})"


class Conversation(models.Model):
    """AI workspace conversation thread, optionally bound to a project."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="conversations",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    title = models.CharField(max_length=200, default="Workspace Session")
    execution_mode = models.CharField(max_length=20, default="local_only")
    provider_used = models.CharField(max_length=120, blank=True, default="")
    model_used = models.CharField(max_length=160, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        proj_name = self.project.name if self.project else "General Workspace"
        return f"{self.title} ({proj_name})"


class ConversationMessage(models.Model):
    """Individual message inside a project conversation."""

    class Role(models.TextChoices):
        SYSTEM = "system", "System"
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"
        TOOL = "tool", "Tool"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    model_used = models.CharField(max_length=160, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]


class UsageLog(models.Model):
    """Token, latency, and model usage telemetry per user/project."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="usage_logs",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usage_logs",
    )
    provider = models.ForeignKey(
        AIProvider,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usage_logs",
    )
    model_id = models.CharField(max_length=160, blank=True, default="")
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.FloatField(default=0.0)
    status = models.CharField(max_length=32, default="ok")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class OrchestrationWorkflow(models.Model):
    """Multi-agent orchestration workflow run coordinated across specialist agents."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="orchestration_workflows",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="orchestration_workflows",
    )
    title = models.CharField(max_length=200, default="Multi-Agent Orchestration")
    project_idea = models.TextField()
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    execution_mode = models.CharField(max_length=20, default="local_only")
    model_id = models.CharField(max_length=160, blank=True, default="qwen2.5-coder:1.5b")
    cloud_consent = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False, db_index=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    lock_token = models.CharField(max_length=64, blank=True, default="")
    current_step = models.PositiveSmallIntegerField(default=0)
    total_steps = models.PositiveSmallIntegerField(default=10)
    error_message = models.TextField(blank=True, default="")
    consolidated_result = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Workflow {self.title} [{self.status}]"


class WorkflowAgentExecution(models.Model):
    """Individual agent execution record inside an orchestration workflow."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(
        OrchestrationWorkflow,
        on_delete=models.CASCADE,
        related_name="agent_executions",
    )
    agent = models.ForeignKey(
        Agent,
        on_delete=models.PROTECT,
        related_name="workflow_executions",
    )
    step_number = models.PositiveSmallIntegerField(default=1)
    agent_role = models.CharField(max_length=80)
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    input_summary = models.TextField(blank=True, default="")
    output_data = models.JSONField(default=dict, blank=True)
    raw_output = models.TextField(blank=True, default="")
    duration_seconds = models.FloatField(default=0.0)
    retry_count = models.PositiveSmallIntegerField(default=0)
    error_details = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["workflow", "step_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["workflow", "step_number"],
                name="uniq_workflow_step",
            ),
        ]

    def __str__(self) -> str:
        return f"Step {self.step_number}: {self.agent_role} ({self.status})"


