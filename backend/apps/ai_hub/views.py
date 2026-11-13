from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsOwner
from apps.ai_hub.models import (
    AIModel,
    AIProvider,
    Agent,
    AgentTask,
    Conversation,
    ConversationMessage,
    OrchestrationWorkflow,
    WorkflowAgentExecution,
)
from apps.ai_hub.serializers import (
    AIModelSerializer,
    AIProviderSerializer,
    AgentSerializer,
    AgentTaskSerializer,
    ArchitectureGenerationRequestSerializer,
    ContextPreviewRequestSerializer,
    ConversationMessageSerializer,
    ConversationSerializer,
    DevelopmentPlanRequestSerializer,
    OrchestrationWorkflowSerializer,
    RequirementsAnalysisRequestSerializer,
    SaveWorkflowTasksRequestSerializer,
    SendChatRequestSerializer,
    StartWorkflowRequestSerializer,
    WorkflowAgentExecutionSerializer,
)
from apps.ai_hub.services import (
    analyze_requirements,
    assign_agent_task,
    cancel_orchestration_workflow,
    create_conversation,
    create_orchestration_workflow,
    create_provider_for_user,
    delete_conversation,
    execute_chat_message,
    generate_architecture,
    generate_development_plan,
    get_conversation_or_404,
    get_project_context,
    get_workflow_or_404,
    list_conversations,
    list_orchestration_workflows,
    rename_conversation,
    run_provider_health_check,
    save_workflow_tasks_to_project,
    stream_chat_message,
    stream_orchestration_workflow,
    sync_registered_agents,
)
from apps.audit.services import log_audit_event
from apps.projects.models import Project
from config.responses import api_error, api_success


class AIProviderViewSet(viewsets.ModelViewSet):
    serializer_class = AIProviderSerializer
    permission_classes = [IsAuthenticated, IsOwner]

    def get_queryset(self):
        return AIProvider.objects.filter(owner=self.request.user)

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        return api_success(self.get_serializer(queryset, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        return api_success(self.get_serializer(instance).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        provider = create_provider_for_user(
            owner=request.user,
            name=data["name"],
            provider_type=data["provider_type"],
            base_url=data.get("base_url", "http://localhost:11434"),
            api_key=data.get("api_key", ""),
            cloud_code_consent=data.get("cloud_code_consent", False),
            timeout_seconds=data.get("timeout_seconds", 60),
            max_retries=data.get("max_retries", 2),
            request=request,
        )
        return api_success(
            self.get_serializer(provider).data,
            message="AI provider configured.",
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        provider = self.get_object()
        serializer = self.get_serializer(provider, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        api_key = serializer.validated_data.pop("api_key", None)
        for attr, val in serializer.validated_data.items():
            setattr(provider, attr, val)
        if api_key is not None:
            provider.set_api_key(api_key)
        provider.save()
        log_audit_event(
            action="ai_provider.update",
            resource_type="AIProvider",
            resource_id=str(provider.id),
            actor=request.user,
            request=request,
        )
        return api_success(self.get_serializer(provider).data, message="AI provider updated.")

    def destroy(self, request, *args, **kwargs):
        provider = self.get_object()
        provider_id = str(provider.id)
        provider.delete()
        log_audit_event(
            action="ai_provider.delete",
            resource_type="AIProvider",
            resource_id=provider_id,
            actor=request.user,
            request=request,
        )
        return api_success(None, message="AI provider removed.")

    @action(detail=True, methods=["post"], url_path="health")
    def health(self, request, pk=None):
        provider = self.get_object()
        report = run_provider_health_check(provider, request=request)
        return api_success(report, message="Provider health check completed.")


class AIModelListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        models_qs = AIModel.objects.filter(provider__owner=request.user).select_related("provider")
        return api_success(AIModelSerializer(models_qs, many=True).data)


class ExecutionModeView(APIView):
    """Inspect or update the user's AI execution mode (local_only, cloud_only, hybrid)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        mode = getattr(request.user.profile, "ai_execution_mode", "local_only")
        return api_success({"ai_execution_mode": mode})

    def patch(self, request):
        new_mode = request.data.get("ai_execution_mode")
        if new_mode not in ("local_only", "cloud_only", "hybrid"):
            raise ValidationError({"ai_execution_mode": "Must be local_only, cloud_only, or hybrid."})
        request.user.profile.ai_execution_mode = new_mode
        request.user.profile.save(update_fields=["ai_execution_mode", "updated_at"])
        return api_success({"ai_execution_mode": new_mode}, message="AI execution mode updated.")


# ---------------------------------------------------------------------------
# Conversation Endpoints
# ---------------------------------------------------------------------------


class ConversationViewSet(viewsets.ModelViewSet):
    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        project_id = self.request.query_params.get("project_id")
        return list_conversations(self.request.user, project_id=project_id)

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        return api_success(self.get_serializer(queryset, many=True).data)

    def retrieve(self, request, pk=None):
        conv = get_conversation_or_404(request.user, pk)
        return api_success(self.get_serializer(conv).data)

    def create(self, request, *args, **kwargs):
        project_id = request.data.get("project_id")
        title = request.data.get("title", "Workspace Session")
        execution_mode = request.data.get("execution_mode", "local_only")
        conv = create_conversation(
            request.user,
            project_id=project_id,
            title=title,
            execution_mode=execution_mode,
        )
        return api_success(
            self.get_serializer(conv).data,
            message="Conversation created.",
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, pk=None):
        new_title = request.data.get("title")
        if not new_title:
            raise ValidationError({"title": "Title cannot be empty."})
        conv = rename_conversation(request.user, pk, new_title)
        return api_success(self.get_serializer(conv).data, message="Conversation renamed.")

    def destroy(self, request, pk=None):
        delete_conversation(request.user, pk)
        return api_success(None, message="Conversation deleted.")


class ConversationMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id):
        conv = get_conversation_or_404(request.user, conversation_id)
        messages = conv.messages.order_by("created_at")
        return api_success(ConversationMessageSerializer(messages, many=True).data)

    def post(self, request, conversation_id):
        serializer = SendChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        asst_msg, resp = execute_chat_message(
            user=request.user,
            conversation_id=conversation_id,
            user_text=data["message"],
            preferred_provider_id=str(data["provider_id"]) if data.get("provider_id") else None,
            preferred_model_id=data.get("model_id"),
            project_id=str(data["project_id"]) if data.get("project_id") else None,
            include_project_context=data.get("include_project_context", True),
            selected_file_paths=data.get("selected_file_paths"),
            cloud_consent=data.get("cloud_consent", False),
        )
        return api_success(
            ConversationMessageSerializer(asst_msg).data,
            message="Message processed.",
            status_code=status.HTTP_201_CREATED,
        )


class ConversationStreamView(APIView):
    """Server-Sent Events (SSE) streaming chat endpoint."""

    permission_classes = [IsAuthenticated]

    def post(self, request, conversation_id):
        serializer = SendChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        stream_gen = stream_chat_message(
            user=request.user,
            conversation_id=conversation_id,
            user_text=data["message"],
            preferred_provider_id=str(data["provider_id"]) if data.get("provider_id") else None,
            preferred_model_id=data.get("model_id"),
            project_id=str(data["project_id"]) if data.get("project_id") else None,
            include_project_context=data.get("include_project_context", True),
            selected_file_paths=data.get("selected_file_paths"),
            cloud_consent=data.get("cloud_consent", False),
        )

        response = StreamingHttpResponse(stream_gen, content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


# ---------------------------------------------------------------------------
# Project Context & Intelligence Endpoints
# ---------------------------------------------------------------------------


class ContextPreviewView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ContextPreviewRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        built, project = get_project_context(
            user=request.user,
            project_id=str(data["project_id"]),
            selected_file_paths=data.get("selected_file_paths"),
            include_context=data.get("include_context", True),
        )
        return api_success(
            {
                "project_id": str(project.id) if project else None,
                "project_name": project.name if project else "",
                "context_sources": built.context_sources,
                "contains_private_code": built.contains_private_code,
                "character_count": built.context_character_count,
                "preview_snippet": built.system_prompt_addition[:1000],
            }
        )


class RequirementsAnalysisView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = RequirementsAnalysisRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        doc = analyze_requirements(
            user=request.user,
            idea=data["idea"],
            project_id=str(data["project_id"]) if data.get("project_id") else None,
            preferred_provider_id=str(data["provider_id"]) if data.get("provider_id") else None,
            preferred_model_id=data.get("model_id"),
            include_project_context=data.get("include_project_context", True),
            cloud_consent=data.get("cloud_consent", False),
        )
        return api_success(doc, message="Requirements analysis generated.")


class ArchitectureGenerationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ArchitectureGenerationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        doc = generate_architecture(
            user=request.user,
            requirements=data["requirements"],
            project_id=str(data["project_id"]) if data.get("project_id") else None,
            preferred_provider_id=str(data["provider_id"]) if data.get("provider_id") else None,
            preferred_model_id=data.get("model_id"),
            include_project_context=data.get("include_project_context", True),
            cloud_consent=data.get("cloud_consent", False),
        )
        return api_success(doc, message="System architecture generated.")


class DevelopmentPlanningView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DevelopmentPlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        doc = generate_development_plan(
            user=request.user,
            requirements_or_architecture=data["requirements_or_architecture"],
            project_id=str(data["project_id"]) if data.get("project_id") else None,
            preferred_provider_id=str(data["provider_id"]) if data.get("provider_id") else None,
            preferred_model_id=data.get("model_id"),
            save_as_tasks=data.get("save_as_tasks", True),
            include_project_context=data.get("include_project_context", True),
            cloud_consent=data.get("cloud_consent", False),
        )
        return api_success(doc, message="Development plan generated.")


# ---------------------------------------------------------------------------
# Agent Endpoints
# ---------------------------------------------------------------------------


class AgentListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if Agent.objects.count() < 10:
            sync_registered_agents()
        agents = Agent.objects.filter(is_active=True)
        return api_success(AgentSerializer(agents, many=True).data)


class AgentTaskListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        tasks = AgentTask.objects.filter(project__owner=request.user).select_related("agent", "project")
        project_id = request.query_params.get("project_id")
        if project_id:
            tasks = tasks.filter(project_id=project_id)
        return api_success(AgentTaskSerializer(tasks[:50], many=True).data)

    def post(self, request):
        serializer = AgentTaskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = serializer.validated_data["project"]
        if project.owner != request.user:
            raise PermissionDenied("You cannot assign agent tasks to another user's project.")
        agent = get_object_or_404(Agent, id=serializer.validated_data["agent"].id, is_active=True)
        task = assign_agent_task(
            user=request.user,
            project=project,
            agent=agent,
            title=serializer.validated_data["title"],
            instructions=serializer.validated_data["instructions"],
            input_context=serializer.validated_data.get("input_context"),
        )
        return api_success(
            AgentTaskSerializer(task).data,
            message="Agent task registered (autonomous execution activates in Phase 3).",
            status_code=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# Phase 3 Multi-Agent Workflow Views
# ---------------------------------------------------------------------------


class OrchestrationWorkflowViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    def list(self, request):
        project_id = request.query_params.get("project_id")
        workflows = list_orchestration_workflows(request.user, project_id=project_id)
        return api_success(OrchestrationWorkflowSerializer(workflows, many=True).data)

    def create(self, request):
        serializer = StartWorkflowRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        workflow = create_orchestration_workflow(
            user=request.user,
            project_idea=data["project_idea"],
            title=data.get("title", "Multi-Agent Orchestration"),
            project_id=str(data["project_id"]) if data.get("project_id") else None,
            execution_mode=data.get("execution_mode", "local_only"),
            model_id=data.get("model_id"),
            cloud_consent=data.get("cloud_consent", False),
        )
        return api_success(
            OrchestrationWorkflowSerializer(workflow).data,
            message="Multi-agent orchestration workflow initialized.",
            status_code=status.HTTP_201_CREATED,
        )

    def retrieve(self, request, pk=None):
        workflow = get_workflow_or_404(request.user, pk)
        return api_success(OrchestrationWorkflowSerializer(workflow).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        workflow = cancel_orchestration_workflow(request.user, pk)
        return api_success(
            OrchestrationWorkflowSerializer(workflow).data,
            message="Orchestration workflow cancelled.",
        )

    @action(detail=True, methods=["post"], url_path="save-tasks")
    def save_tasks(self, request, pk=None):
        serializer = SaveWorkflowTasksRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project_id = str(serializer.validated_data["project_id"])

        created_tasks = save_workflow_tasks_to_project(
            user=request.user,
            workflow_id=pk,
            project_id=project_id,
        )
        return api_success(
            AgentTaskSerializer(created_tasks, many=True).data,
            message=f"Successfully persisted {len(created_tasks)} development tasks to project.",
            status_code=status.HTTP_201_CREATED,
        )


class OrchestrationStreamView(APIView):
    """Server-Sent Events (SSE) streaming endpoint for live workflow execution progress."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        workflow = get_workflow_or_404(request.user, str(pk))
        if workflow.is_locked and workflow.status == OrchestrationWorkflow.Status.RUNNING:
            return Response(
                {
                    "error": "Workflow is currently running in another process.",
                    "code": "workflow_locked",
                    "status": "conflict",
                },
                status=status.HTTP_409_CONFLICT,
            )

        generator = stream_orchestration_workflow(request.user, str(pk))
        response = StreamingHttpResponse(generator, content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response

