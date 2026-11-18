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
    SyncApplyRequestSerializer,
    SyncPreviewRequestSerializer,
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
                code="execution_error",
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
                code="invalid_state",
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


class WorkspaceSyncPreviewView(APIView):
    """Compares local desktop file metadata with backend workspace files to build a sync plan."""

    permission_classes = [IsAuthenticated]

    def post(self, request, project_id):
        import hashlib
        from ai_engine.code_generation.workspace_manager import WorkspaceManager

        project = get_object_or_404(Project, id=project_id, owner=request.user)
        serializer = SyncPreviewRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        local_files = serializer.validated_data["local_files"]
        base_hashes = serializer.validated_data.get("base_hashes", {})

        wm = WorkspaceManager(str(project.id))
        server_files = wm.list_files()

        remote_map = {}
        for sf in server_files:
            try:
                content = wm.read_file(sf.path)
                h = hashlib.sha256(content.encode("utf-8")).hexdigest()
                remote_map[sf.path] = {
                    "path": sf.path,
                    "size_bytes": sf.size_bytes,
                    "sha256_hash": h,
                    "modified_at": getattr(sf, "modified_at", "") or "",
                }
            except Exception:
                continue

        local_map = {f["path"]: f for f in local_files}
        all_paths = sorted(set(local_map.keys()) | set(remote_map.keys()))

        items = []
        to_upload = 0
        to_download = 0
        conflicts = 0
        up_to_date = 0

        for p in all_paths:
            loc = local_map.get(p)
            rem = remote_map.get(p)
            base_h = base_hashes.get(p)

            if loc and rem:
                if loc["sha256_hash"] == rem["sha256_hash"]:
                    items.append({
                        "path": p,
                        "action": "up_to_date",
                        "local_hash": loc["sha256_hash"],
                        "remote_hash": rem["sha256_hash"],
                        "reason": "Files are identical.",
                    })
                    up_to_date += 1
                else:
                    local_changed = base_h is None or base_h != loc["sha256_hash"]
                    remote_changed = base_h is None or base_h != rem["sha256_hash"]
                    if local_changed and remote_changed and base_h is not None:
                        items.append({
                            "path": p,
                            "action": "conflict",
                            "local_hash": loc["sha256_hash"],
                            "remote_hash": rem["sha256_hash"],
                            "reason": "Conflict: Modified both locally and on server.",
                        })
                        conflicts += 1
                    elif local_changed:
                        items.append({
                            "path": p,
                            "action": "upload",
                            "local_hash": loc["sha256_hash"],
                            "remote_hash": rem["sha256_hash"],
                            "reason": "Local changes to push.",
                        })
                        to_upload += 1
                    else:
                        items.append({
                            "path": p,
                            "action": "download",
                            "local_hash": loc["sha256_hash"],
                            "remote_hash": rem["sha256_hash"],
                            "reason": "Remote changes to pull.",
                        })
                        to_download += 1
            elif loc and not rem:
                items.append({
                    "path": p,
                    "action": "upload",
                    "local_hash": loc["sha256_hash"],
                    "remote_hash": None,
                    "reason": "New local file.",
                })
                to_upload += 1
            elif rem and not loc:
                items.append({
                    "path": p,
                    "action": "download",
                    "local_hash": None,
                    "remote_hash": rem["sha256_hash"],
                    "reason": "New remote file.",
                })
                to_download += 1

        return api_success({
            "items": items,
            "to_upload_count": to_upload,
            "to_download_count": to_download,
            "conflicts_count": conflicts,
            "up_to_date_count": up_to_date,
            "remote_files": list(remote_map.values()),
        })


class WorkspaceSyncApplyView(APIView):
    """Applies push/pull synchronization changes between desktop agent and backend workspace."""

    permission_classes = [IsAuthenticated]

    def post(self, request, project_id):
        from pathlib import Path
        from ai_engine.code_generation.workspace_manager import WorkspaceManager

        project = get_object_or_404(Project, id=project_id, owner=request.user)
        serializer = SyncApplyRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        direction = serializer.validated_data["direction"]
        files = serializer.validated_data.get("files", [])

        wm = WorkspaceManager(str(project.id))

        checkpoint_id = ""
        try:
            from apps.vcs_hub.services import create_project_checkpoint
            cp = create_project_checkpoint(
                project=project,
                user=request.user,
                trigger_reason="pre_repair",
                message=f"Pre-sync checkpoint for desktop local agent ({direction})",
            )
            checkpoint_id = cp.checkpoint_id
        except Exception:
            pass

        applied_count = 0
        pulled_files = []

        if direction == "push":
            for f in files:
                rel_path = f["path"]
                content = f["content"]
                wm.write_file(rel_path, content)
                ProjectFile.objects.update_or_create(
                    project=project,
                    path=rel_path,
                    defaults={
                        "content": content,
                        "is_directory": False,
                    },
                )
                applied_count += 1
        else:
            server_files = wm.list_files()
            for sf in server_files:
                try:
                    content = wm.read_file(sf.path)
                    pulled_files.append({
                        "path": sf.path,
                        "content": content,
                        "size_bytes": sf.size_bytes,
                    })
                    applied_count += 1
                except Exception:
                    continue

        log_audit_event(
            action="workspace.desktop_sync_applied",
            resource_type="Project",
            resource_id=str(project.id),
            actor=request.user,
            request=request,
            details={"direction": direction, "count": applied_count, "checkpoint_id": checkpoint_id},
        )

        return api_success({
            "direction": direction,
            "applied_count": applied_count,
            "checkpoint_id": checkpoint_id,
            "files": pulled_files if direction == "pull" else [],
        })
