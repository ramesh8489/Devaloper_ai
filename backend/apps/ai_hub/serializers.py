from rest_framework import serializers

from apps.ai_hub.models import (
    AIModel,
    AIProvider,
    Agent,
    AgentTask,
    CodeGenerationSession,
    Conversation,
    ConversationMessage,
    FileChangeApproval,
    GeneratedFileRecord,
    OrchestrationWorkflow,
    WorkflowAgentExecution,
    WorkspaceOperationAudit,
)


class AIProviderSerializer(serializers.ModelSerializer):
    api_key = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_api_key = serializers.BooleanField(read_only=True)

    class Meta:
        model = AIProvider
        fields = (
            "id",
            "name",
            "provider_type",
            "base_url",
            "api_key",
            "has_api_key",
            "is_local",
            "is_active",
            "cloud_code_consent",
            "timeout_seconds",
            "max_retries",
            "last_health_status",
            "last_health_detail",
            "last_checked_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "is_local",
            "has_api_key",
            "last_health_status",
            "last_health_detail",
            "last_checked_at",
            "created_at",
            "updated_at",
        )

    def validate(self, attrs):
        provider_type = attrs.get(
            "provider_type",
            getattr(self.instance, "provider_type", AIProvider.ProviderType.OLLAMA),
        )
        base_url = attrs.get("base_url", getattr(self.instance, "base_url", ""))
        if provider_type == AIProvider.ProviderType.OLLAMA and not base_url:
            attrs["base_url"] = "http://localhost:11434"
        elif provider_type != AIProvider.ProviderType.OLLAMA and not base_url:
            raise serializers.ValidationError({"base_url": "Base URL is required for cloud providers."})
        return attrs


class AIModelSerializer(serializers.ModelSerializer):
    provider_name = serializers.CharField(source="provider.name", read_only=True)
    provider_type = serializers.CharField(source="provider.provider_type", read_only=True)
    is_local = serializers.BooleanField(source="provider.is_local", read_only=True)

    class Meta:
        model = AIModel
        fields = (
            "id",
            "provider",
            "provider_name",
            "provider_type",
            "is_local",
            "model_id",
            "display_name",
            "context_window",
            "supports_tools",
            "is_default",
            "is_available",
            "metadata",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


class AgentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Agent
        fields = (
            "id",
            "agent_key",
            "name",
            "role",
            "description",
            "allowed_tools",
            "permission_config",
            "is_active",
            "created_at",
            "updated_at",
        )


class AgentTaskSerializer(serializers.ModelSerializer):
    agent_name = serializers.CharField(source="agent.name", read_only=True)
    agent_key = serializers.CharField(source="agent.agent_key", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = AgentTask
        fields = (
            "id",
            "project",
            "project_name",
            "agent",
            "agent_key",
            "agent_name",
            "title",
            "instructions",
            "status",
            "input_context",
            "output_summary",
            "metadata",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "output_summary", "metadata", "created_at", "updated_at")


class ConversationMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversationMessage
        fields = (
            "id",
            "conversation",
            "role",
            "content",
            "model_used",
            "metadata",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class ConversationSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True, default=None)
    messages = ConversationMessageSerializer(many=True, read_only=True)
    message_count = serializers.IntegerField(source="messages.count", read_only=True)

    class Meta:
        model = Conversation
        fields = (
            "id",
            "project",
            "project_name",
            "title",
            "execution_mode",
            "provider_used",
            "model_used",
            "message_count",
            "messages",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "provider_used", "model_used", "message_count", "created_at", "updated_at")


class SendChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(min_length=1)
    provider_id = serializers.UUIDField(required=False, allow_null=True)
    model_id = serializers.CharField(required=False, allow_blank=True)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    include_project_context = serializers.BooleanField(default=True)
    selected_file_paths = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    cloud_consent = serializers.BooleanField(default=False)
    stream = serializers.BooleanField(default=True)


class RequirementsAnalysisRequestSerializer(serializers.Serializer):
    idea = serializers.CharField(min_length=5)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    provider_id = serializers.UUIDField(required=False, allow_null=True)
    model_id = serializers.CharField(required=False, allow_blank=True)
    include_project_context = serializers.BooleanField(default=True)
    cloud_consent = serializers.BooleanField(default=False)


class ArchitectureGenerationRequestSerializer(serializers.Serializer):
    requirements = serializers.DictField(required=True)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    provider_id = serializers.UUIDField(required=False, allow_null=True)
    model_id = serializers.CharField(required=False, allow_blank=True)
    include_project_context = serializers.BooleanField(default=True)
    cloud_consent = serializers.BooleanField(default=False)


class DevelopmentPlanRequestSerializer(serializers.Serializer):
    requirements_or_architecture = serializers.DictField(required=True)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    provider_id = serializers.UUIDField(required=False, allow_null=True)
    model_id = serializers.CharField(required=False, allow_blank=True)
    save_as_tasks = serializers.BooleanField(default=True)
    include_project_context = serializers.BooleanField(default=True)
    cloud_consent = serializers.BooleanField(default=False)


class ContextPreviewRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    selected_file_paths = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    include_context = serializers.BooleanField(default=True)


class WorkflowAgentExecutionSerializer(serializers.ModelSerializer):
    agent_name = serializers.CharField(source="agent.name", read_only=True)
    agent_key = serializers.CharField(source="agent.agent_key", read_only=True)

    class Meta:
        model = WorkflowAgentExecution
        fields = (
            "id",
            "workflow",
            "step_number",
            "agent_role",
            "agent_name",
            "agent_key",
            "status",
            "input_summary",
            "output_data",
            "duration_seconds",
            "retry_count",
            "error_details",
            "started_at",
            "completed_at",
            "created_at",
        )
        read_only_fields = fields


class OrchestrationWorkflowSerializer(serializers.ModelSerializer):
    agent_executions = WorkflowAgentExecutionSerializer(many=True, read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True, allow_null=True)

    class Meta:
        model = OrchestrationWorkflow
        fields = (
            "id",
            "owner",
            "project",
            "project_name",
            "title",
            "project_idea",
            "status",
            "execution_mode",
            "model_id",
            "cloud_consent",
            "is_locked",
            "current_step",
            "total_steps",
            "error_message",
            "consolidated_result",
            "agent_executions",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "owner",
            "is_locked",
            "current_step",
            "total_steps",
            "error_message",
            "consolidated_result",
            "agent_executions",
            "started_at",
            "completed_at",
            "created_at",
            "updated_at",
        )


class StartWorkflowRequestSerializer(serializers.Serializer):
    project_idea = serializers.CharField(min_length=5)
    title = serializers.CharField(required=False, default="Multi-Agent Orchestration", max_length=200)
    project_id = serializers.UUIDField(required=False, allow_null=True)
    execution_mode = serializers.ChoiceField(
        choices=["local_only", "hybrid", "cloud_only"], required=False, default="local_only"
    )
    model_id = serializers.CharField(required=False, allow_blank=True)
    cloud_consent = serializers.BooleanField(default=False)


class SaveWorkflowTasksRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)


class GeneratedFileRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = GeneratedFileRecord
        fields = (
            "id",
            "path",
            "operation",
            "language",
            "original_content",
            "generated_content",
            "original_hash",
            "generated_hash",
            "diff_content",
            "added_lines",
            "removed_lines",
            "is_valid",
            "validation_errors",
            "status",
            "created_at",
        )
        read_only_fields = fields


class FileChangeApprovalSerializer(serializers.ModelSerializer):
    approved_by_username = serializers.CharField(source="approved_by.username", read_only=True)

    class Meta:
        model = FileChangeApproval
        fields = (
            "id",
            "session_id",
            "decision",
            "approved_by",
            "approved_by_username",
            "approved_hashes",
            "decision_notes",
            "created_at",
        )
        read_only_fields = fields


class CodeGenerationSessionSerializer(serializers.ModelSerializer):
    files = GeneratedFileRecordSerializer(many=True, read_only=True)
    approval = FileChangeApprovalSerializer(read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)

    class Meta:
        model = CodeGenerationSession
        fields = (
            "id",
            "owner",
            "project",
            "project_name",
            "workflow",
            "task",
            "task_title",
            "title",
            "status",
            "execution_mode",
            "model_id",
            "cloud_consent",
            "manifest_data",
            "user_instructions",
            "error_message",
            "files",
            "approval",
            "applied_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "owner",
            "status",
            "manifest_data",
            "error_message",
            "files",
            "approval",
            "applied_at",
            "created_at",
            "updated_at",
        )


class CreateCodeGenSessionRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    workflow_id = serializers.UUIDField(required=False, allow_null=True)
    task_id = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(required=False, max_length=200, default="Code Generation Session")
    user_instructions = serializers.CharField(required=False, allow_blank=True, default="")
    execution_mode = serializers.ChoiceField(
        choices=["local_only", "hybrid", "cloud_only"], required=False, default="local_only"
    )
    model_id = serializers.CharField(required=False, allow_blank=True, default="qwen2.5-coder:1.5b")
    cloud_consent = serializers.BooleanField(required=False, default=False)


class ApprovalRequestSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approved", "rejected"], default="approved")
    decision_notes = serializers.CharField(required=False, allow_blank=True, default="")


