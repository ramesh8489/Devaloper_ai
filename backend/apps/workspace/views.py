from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.ai_hub.models import AIProvider, AgentTask, Conversation
from apps.audit.services import log_audit_event
from apps.projects.models import Project, ProjectFile
from apps.projects.serializers import (
    CheckpointSerializer,
    GitRepositorySerializer,
    ProjectFileSerializer,
    ProjectSerializer,
)
from apps.workspace.models import Execution
from apps.workspace.serializers import (
    CreateExecutionRequestSerializer,
    DockerStatusSerializer,
    ExecutionSerializer,
)
from apps.workspace.services import (
    build_phase1_docker_policy,
    cancel_sandboxed_execution,
    cleanup_stale_containers,
    get_docker_status,
    list_execution_runtimes,
    sanitize_workspace_relative_path,
    trigger_sandboxed_execution,
)
from config.responses import api_error, api_success


class WorkspaceDetailView(APIView):
    """Returns full IDE workspace state for an owned project."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = get_object_or_404(
            Project.objects.select_related("configuration", "git_repository"),
            id=project_id,
            owner=request.user,
        )
        files = ProjectFile.objects.filter(project=project).order_by("is_directory", "path")
        tasks = AgentTask.objects.filter(project=project).select_related("agent")[:20]
        executions = Execution.objects.filter(project=project)[:10]
        checkpoints = project.checkpoints.all()[:10]
        providers_count = AIProvider.objects.filter(owner=request.user, is_active=True).count()
        conversations = list(
            Conversation.objects.filter(project=project, owner=request.user).values("id", "title", "updated_at")[:10]
        )

        ai_notice = (
            None
            if providers_count > 0
            else (
                "No AI model provider is configured yet. Connect local Ollama or add a cloud "
                "provider in Model Providers to enable AI interactions in subsequent phases."
            )
        )

        return api_success(
            {
                "project": ProjectSerializer(project).data,
                "git": GitRepositorySerializer(project.git_repository).data
                if hasattr(project, "git_repository")
                else None,
                "files": ProjectFileSerializer(files, many=True).data,
                "agent_tasks": [
                    {
                        "id": str(t.id),
                        "agent_name": t.agent.name,
                        "title": t.title,
                        "status": t.status,
                        "created_at": t.created_at,
                    }
                    for t in tasks
                ],
                "executions": ExecutionSerializer(executions, many=True).data,
                "checkpoints": CheckpointSerializer(checkpoints, many=True).data,
                "conversations": conversations,
                "workspace_policy": build_phase1_docker_policy(project),
                "ai_status": {
                    "configured_providers": providers_count,
                    "autonomous_execution_enabled": False,
                    "notice": ai_notice,
                },
            }
        )


class WorkspaceFilesView(APIView):
    """Lists or safely creates/updates files inside an owned project's workspace."""

    permission_classes = [IsAuthenticated]

    def get(self, request, project_id):
        project = get_object_or_404(Project, id=project_id, owner=request.user)
        files = ProjectFile.objects.filter(project=project).order_by("is_directory", "path")
        return api_success(ProjectFileSerializer(files, many=True).data)

    def post(self, request, project_id):
        project = get_object_or_404(Project, id=project_id, owner=request.user)
        raw_path = request.data.get("path", "")
        safe_path = sanitize_workspace_relative_path(raw_path)
        content = request.data.get("content", "")
        language = request.data.get("language", "plaintext")

        file_obj, created = ProjectFile.objects.update_or_create(
            project=project,
            path=safe_path,
            defaults={
                "content": content,
                "language": language,
                "is_directory": bool(request.data.get("is_directory", False)),
            },
        )
        log_audit_event(
            action="workspace.file_save",
            resource_type="ProjectFile",
            resource_id=str(file_obj.id),
            actor=request.user,
            request=request,
            details={"project_id": str(project.id), "path": safe_path, "created": created},
        )
        return api_success(
            ProjectFileSerializer(file_obj).data,
            message="Workspace file saved.",
            status_code=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class DockerStatusView(APIView):
    """Returns verified Docker connectivity and platform status."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        force_refresh = request.query_params.get("refresh", "false").lower() == "true"
        status_data = get_docker_status(force_refresh=force_refresh)
        return api_success(DockerStatusSerializer(status_data).data)


class RuntimeListView(APIView):
    """Returns allowlisted container runtimes for code execution."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        runtimes = list_execution_runtimes()
        return api_success(runtimes)


class ExecutionListView(APIView):
    """Lists previous executions or triggers a new sandboxed execution."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Execution.objects.filter(project__owner=request.user).select_related("project")
        project_id = request.query_params.get("project_id")
        if project_id:
            qs = qs.filter(project_id=project_id)
        return api_success(ExecutionSerializer(qs[:50], many=True).data)

    def post(self, request):
        serializer = CreateExecutionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        project = get_object_or_404(Project, id=data["project_id"], owner=request.user)

        try:
            execution = trigger_sandboxed_execution(
                project=project,
                user=request.user,
                runtime=data.get("runtime", "python3"),
                entry_file=data["entry_file"],
                command_args=data.get("command_args", []),
                timeout_seconds=data.get("timeout_seconds", 30),
                request=request,
            )
            return api_success(
                ExecutionSerializer(execution).data,
                message="Execution finished.",
                status_code=status.HTTP_201_CREATED,
            )
        except Exception as exc:
            return api_error(
                message=f"Execution error: {exc}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )


class ExecutionDetailView(APIView):
    """Retrieves full details and output logs of an execution."""

    permission_classes = [IsAuthenticated]

    def get(self, request, execution_id):
        execution = get_object_or_404(
            Execution.objects.select_related("project"),
            id=execution_id,
            project__owner=request.user,
        )
        return api_success(ExecutionSerializer(execution).data)


class ExecutionCancelView(APIView):
    """Cancels an in-flight execution container."""

    permission_classes = [IsAuthenticated]

    def post(self, request, execution_id):
        execution = get_object_or_404(
            Execution.objects.select_related("project"),
            id=execution_id,
            project__owner=request.user,
        )
        if execution.status not in (Execution.Status.RUNNING, Execution.Status.PENDING):
            return api_error(
                message=f"Execution is in '{execution.status}' state and cannot be cancelled.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        cancel_sandboxed_execution(execution, user=request.user, request=request)
        return api_success(
            ExecutionSerializer(execution).data,
            message="Execution successfully cancelled.",
        )


class ExecutionCleanupView(APIView):
    """Cleans up any orphaned DevForge containers."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        cleaned = cleanup_stale_containers()
        return api_success({"cleaned_containers": cleaned}, message=f"Cleaned up {cleaned} container(s).")
