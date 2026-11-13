"""API Views for Phase 4 Autonomous Code Generation, Staging, Diffs, Approval, and Application."""

from __future__ import annotations

import json
import logging
from typing import Any

from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.ai_hub.codegen_services import (
    apply_session_changes,
    approve_or_reject_session,
    create_codegen_session,
    generate_session_files,
    plan_session_manifest,
)
from apps.ai_hub.models import CodeGenerationSession
from apps.ai_hub.serializers import (
    ApprovalRequestSerializer,
    CodeGenerationSessionSerializer,
    CreateCodeGenSessionRequestSerializer,
    FileChangeApprovalSerializer,
    GeneratedFileRecordSerializer,
)
from config.responses import api_error, api_success

logger = logging.getLogger(__name__)


def sse_event(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


class CodeGenerationSessionListCreateView(APIView):
    """List or create code generation sessions."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        project_id = request.query_params.get("project_id")
        qs = CodeGenerationSession.objects.filter(owner=request.user)
        if project_id:
            qs = qs.filter(project_id=project_id)
        serializer = CodeGenerationSessionSerializer(qs[:50], many=True)
        return api_success(serializer.data)

    def post(self, request):
        serializer = CreateCodeGenSessionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        session = create_codegen_session(
            user=request.user,
            project_id=str(data["project_id"]),
            workflow_id=str(data["workflow_id"]) if data.get("workflow_id") else None,
            task_id=str(data["task_id"]) if data.get("task_id") else None,
            title=data.get("title", "Code Generation Session"),
            user_instructions=data.get("user_instructions", ""),
            execution_mode=data.get("execution_mode", "local_only"),
            model_id=data.get("model_id", "qwen2.5-coder:1.5b"),
            cloud_consent=data.get("cloud_consent", False),
        )
        return api_success(CodeGenerationSessionSerializer(session).data, status_code=status.HTTP_201_CREATED)


class CodeGenerationSessionDetailView(APIView):
    """Retrieve or discard a code generation session."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(
            CodeGenerationSession.objects.prefetch_related("files"),
            id=session_id,
            owner=request.user,
        )
        return api_success(CodeGenerationSessionSerializer(session).data)

    def delete(self, request, session_id):
        session = get_object_or_404(CodeGenerationSession, id=session_id, owner=request.user)
        session.status = CodeGenerationSession.Status.CANCELLED
        session.save(update_fields=["status", "updated_at"])
        return api_success({"id": str(session.id), "status": "cancelled"})


class CodeGenerationPlanView(APIView):
    """Triggers file planning and generates FileManifest for a session."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = plan_session_manifest(session_id, request.user)
        return api_success(CodeGenerationSessionSerializer(session).data)


class CodeGenerationGenerateView(APIView):
    """Synchronously or asynchronously triggers code generation and diff calculation."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = generate_session_files(session_id, request.user)
        return api_success(CodeGenerationSessionSerializer(session).data)


class CodeGenerationDiffView(APIView):
    """Retrieves diffs for all generated files in a session."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(CodeGenerationSession, id=session_id, owner=request.user)
        files = session.files.all()
        diffs = [
            {
                "path": f.path,
                "operation": f.operation,
                "diff": f.diff_content,
                "added_lines": f.added_lines,
                "removed_lines": f.removed_lines,
                "original_hash": f.original_hash,
                "generated_hash": f.generated_hash,
                "is_valid": f.is_valid,
                "validation_errors": f.validation_errors,
            }
            for f in files
        ]
        return api_success({"session_id": str(session.id), "status": session.status, "diffs": diffs})


class CodeGenerationApprovalView(APIView):
    """Submits user approval or rejection for generated file changes."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        serializer = ApprovalRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        notes = serializer.validated_data.get("decision_notes", "")

        approval = approve_or_reject_session(session_id, request.user, decision, notes)
        return api_success(FileChangeApprovalSerializer(approval).data)


class CodeGenerationApplyView(APIView):
    """Applies approved code generation files to the managed workspace."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        result = apply_session_changes(session_id, request.user)
        return api_success(
            {
                "session_id": str(session_id),
                "status": "applied",
                "applied_files": result.applied_files,
                "failed_files": result.failed_files,
                "compensation_applied": result.compensation_applied,
            }
        )


class CodeGenerationStreamView(APIView):
    """Server-Sent Events endpoint streaming real-time code generation progress."""

    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(CodeGenerationSession, id=session_id, owner=request.user)

        def event_stream():
            yield sse_event("session_start", {"session_id": str(session.id), "status": "generating"})
            try:
                progress_events = []

                def on_progress(idx: int, total: int, path: str):
                    progress_events.append({"idx": idx, "total": total, "path": path})

                updated_session = generate_session_files(
                    str(session.id),
                    request.user,
                    progress_callback=on_progress,
                )

                for p in progress_events:
                    yield sse_event("file_progress", p)

                yield sse_event(
                    "session_ready",
                    {
                        "session_id": str(session.id),
                        "status": updated_session.status,
                        "file_count": updated_session.files.count(),
                    },
                )
            except Exception as exc:
                yield sse_event("session_error", {"session_id": str(session.id), "error": str(exc)})

        response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response

