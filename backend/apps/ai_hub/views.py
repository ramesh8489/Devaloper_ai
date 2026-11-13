from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.permissions import IsOwner
from apps.ai_hub.models import AIModel, AIProvider, Agent, AgentTask
from apps.ai_hub.serializers import (
    AIModelSerializer,
    AIProviderSerializer,
    AgentSerializer,
    AgentTaskSerializer,
)
from apps.ai_hub.services import (
    assign_agent_task,
    create_provider_for_user,
    run_provider_health_check,
    sync_registered_agents,
)
from apps.audit.services import log_audit_event
from apps.projects.models import Project
from config.responses import api_success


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
            timeout_seconds=data.get("timeout_seconds", 30),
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

