from django.db.models import Sum
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.permissions import IsDeveloperOrAdmin, IsOwner
from apps.ai_hub.models import Agent, AgentTask, UsageLog
from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event
from apps.projects.models import Project
from apps.projects.serializers import ProjectSerializer
from apps.projects.services import create_project_with_foundation, update_project_with_config
from apps.workspace.models import Execution
from config.responses import api_success


class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated, IsDeveloperOrAdmin, IsOwner]

    def get_queryset(self):
        return (
            Project.objects.filter(owner=self.request.user)
            .select_related("configuration", "git_repository")
            .prefetch_related("files")
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        status_filter = request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        search = request.query_params.get("search")
        if search:
            queryset = queryset.filter(name__icontains=search)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        return api_success(self.get_serializer(queryset, many=True).data)

    def retrieve(self, request, *args, **kwargs):
        project = self.get_object()
        return api_success(self.get_serializer(project).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = create_project_with_foundation(
            owner=request.user,
            validated_data=serializer.validated_data,
            request=request,
        )
        return api_success(
            self.get_serializer(project).data,
            message="Project created successfully.",
            status_code=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):
        project = self.get_object()
        serializer = self.get_serializer(project, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_project_with_config(
            project=project,
            validated_data=serializer.validated_data,
            actor=request.user,
            request=request,
        )
        return api_success(self.get_serializer(updated).data, message="Project updated successfully.")

    def update(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        project = self.get_object()
        project_id = str(project.id)
        project_name = project.name
        project.delete()
        log_audit_event(
            action="project.delete",
            resource_type="Project",
            resource_id=project_id,
            actor=request.user,
            request=request,
            details={"name": project_name},
        )
        return api_success(None, message="Project deleted successfully.", status_code=status.HTTP_200_OK)


class DashboardSummaryView(APIView):
    """Real database-backed overview metrics for the Dashboard."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user_projects = Project.objects.filter(owner=request.user)
        total_projects = user_projects.count()
        active_projects = user_projects.filter(status=Project.Status.ACTIVE).count()
        completed_projects = user_projects.filter(status=Project.Status.COMPLETED).count()

        recent_projects = ProjectSerializer(user_projects[:5], many=True).data
        recent_executions = list(
            Execution.objects.filter(project__owner=request.user)
            .values("id", "project_id", "project__name", "environment", "command", "status", "created_at")[:5]
        )
        recent_activities = list(
            AuditLog.objects.filter(actor=request.user)
            .values("id", "action", "resource_type", "resource_id", "status", "created_at")[:8]
        )
        usage_agg = UsageLog.objects.filter(user=request.user).aggregate(
            total_tokens=Sum("total_tokens"),
            prompt_tokens=Sum("prompt_tokens"),
            completion_tokens=Sum("completion_tokens"),
        )
        agent_count = Agent.objects.filter(is_active=True).count()
        active_tasks = AgentTask.objects.filter(
            project__owner=request.user,
            status__in=[AgentTask.Status.QUEUED, AgentTask.Status.RUNNING],
        ).count()

        return api_success(
            {
                "stats": {
                    "total_projects": total_projects,
                    "active_projects": active_projects,
                    "completed_projects": completed_projects,
                    "registered_agents": agent_count,
                    "active_agent_tasks": active_tasks,
                },
                "recent_projects": recent_projects,
                "recent_executions": recent_executions,
                "recent_activities": recent_activities,
                "resource_usage": {
                    "total_tokens": usage_agg["total_tokens"] or 0,
                    "prompt_tokens": usage_agg["prompt_tokens"] or 0,
                    "completion_tokens": usage_agg["completion_tokens"] or 0,
                },
            }
        )

