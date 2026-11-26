"""Backend service orchestration for Phase 4 Code Generation, Diffing, and Application."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.code_generation.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    FileApplicationResult,
    FileManifest,
    FileOperation,
    FilePlanEntry,
    GeneratedFileResult,
    GenerationSessionStatus,
)
from ai_engine.code_generation.exceptions import (
    ApprovalRequiredError,
    CodeGenerationError,
    FileApplicationError,
    StaleFileHashError,
)
from ai_engine.code_generation.generation_context import GenerationContext
from ai_engine.code_generation.generation_engine import GenerationEngine
from ai_engine.code_generation.workspace_manager import (
    WorkspaceManager,
    compute_sha256,
)
from ai_engine.providers.base import (
    AIExecutionMode,
    CloudConsentRequiredError,
    PrivacyInvariantError,
)
from ai_engine.router.model_router import ModelRouter
from apps.ai_hub.models import (
    AgentTask,
    CodeGenerationSession,
    FileChangeApproval,
    GeneratedFileRecord,
    OrchestrationWorkflow,
    WorkspaceOperationAudit,
)
from apps.ai_hub.services import build_user_model_router
from apps.projects.models import Project, ProjectFile

logger = logging.getLogger(__name__)


def get_workspace_for_project(project_id: str) -> WorkspaceManager:
    """Builds a WorkspaceManager bound to the configured DEVFORGE_WORKSPACE_ROOT."""
    custom_root = getattr(settings, "DEVFORGE_WORKSPACE_ROOT", None)
    root_path = Path(custom_root).resolve() if custom_root else None
    return WorkspaceManager(str(project_id), workspace_root=root_path)


def create_codegen_session(
    user: Any,
    project_id: str,
    workflow_id: str | None = None,
    task_id: str | None = None,
    title: str = "Code Generation Session",
    user_instructions: str = "",
    execution_mode: str = "local_only",
    model_id: str = "qwen2.5-coder:1.5b",
    cloud_consent: bool = False,
) -> CodeGenerationSession:
    """Creates a new code generation session owned by the authenticated user."""
    project = get_object_or_404(Project, id=project_id, owner=user)

    workflow = None
    if workflow_id:
        workflow = get_object_or_404(OrchestrationWorkflow, id=workflow_id, owner=user)

    task = None
    if task_id:
        try:
            task = AgentTask.objects.filter(id=task_id, project=project).first()
        except Exception:
            pass
        if not task:
            task = AgentTask.objects.filter(project=project, title__icontains=task_id).first()

    if not task and title:
        clean_title = title.replace("CodeGen: ", "").strip()
        task = AgentTask.objects.filter(project=project, title__icontains=clean_title).first()

    session = CodeGenerationSession.objects.create(
        owner=user,
        project=project,
        workflow=workflow,
        task=task,
        title=title or (f"CodeGen for {task.title}" if task else "Code Generation Session"),
        user_instructions=user_instructions,
        execution_mode=execution_mode,
        model_id=model_id or "qwen2.5-coder:1.5b",
        cloud_consent=cloud_consent,
        status=CodeGenerationSession.Status.PENDING,
    )
    return session


def build_context_for_session(session: CodeGenerationSession) -> GenerationContext:
    """Builds a GenerationContext pulling blueprint, task, and workspace scan."""
    project = session.project
    config = getattr(project, "configuration", None)

    task_title = session.task.title if session.task else session.title
    task_instructions = (
        getattr(session.task, "instructions", "") or session.user_instructions
        if session.task
        else session.user_instructions
    )
    task_expected = ""
    if session.task:
        task_expected = (
            getattr(session.task, "expected_output", "")
            or (session.task.metadata.get("expected_output", "") if isinstance(getattr(session.task, "metadata", None), dict) else "")
            or getattr(session.task, "output_summary", "")
        )

    blueprint = {}
    if session.workflow and session.workflow.consolidated_result:
        blueprint = session.workflow.consolidated_result

    ws = get_workspace_for_project(str(project.id))
    scanned_files = ws.list_files()

    return GenerationContext(
        project_id=str(project.id),
        project_name=project.name,
        preferred_frontend=config.preferred_frontend if config else "React + TypeScript + Vite",
        preferred_backend=config.preferred_backend if config else "Django + DRF",
        database_engine=config.database_engine if config else "PostgreSQL",
        workflow_id=str(session.workflow.id) if session.workflow else "",
        task_id=str(session.task.id) if session.task else "",
        task_title=task_title,
        task_instructions=task_instructions,
        task_expected_output=task_expected,
        user_instructions=session.user_instructions,
        blueprint_summary=blueprint,
        existing_files=scanned_files,
    )


def plan_session_manifest(session_id: str, user: Any) -> CodeGenerationSession:
    """Step 1: Executes file planning and persists manifest and file placeholders."""
    session = get_object_or_404(CodeGenerationSession, id=session_id, owner=user)
    context = build_context_for_session(session)
    ws = get_workspace_for_project(str(session.project.id))

    router, _, _ = build_user_model_router(user, explicit_mode=session.execution_mode)
    engine = GenerationEngine(ws, router, preferred_model_id=session.model_id)

    manifest: FileManifest = engine.plan_manifest(context)

    # Persist manifest data
    session.manifest_data = manifest.model_dump()
    session.status = CodeGenerationSession.Status.PENDING
    session.error_message = ""
    session.save(update_fields=["manifest_data", "status", "error_message", "updated_at"])

    # Create/update planned GeneratedFileRecord placeholders
    with transaction.atomic():
        # Remove existing records for this session to align with the new plan
        session.files.all().delete()
        for entry in manifest.files:
            orig_content = ""
            orig_hash = ""
            if ws.file_exists(entry.path):
                orig_content = ws.read_file(entry.path)
                orig_hash = compute_sha256(orig_content)

            GeneratedFileRecord.objects.create(
                session=session,
                path=entry.path,
                operation=entry.operation.value,
                language=entry.language,
                original_content=orig_content,
                original_hash=orig_hash,
                status="pending",
            )

    return session


def generate_session_files(
    session_id: str,
    user: Any,
    *,
    is_cancelled: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> CodeGenerationSession:
    """Step 2: Generates source files, stages them in .devforge/staging, and calculates diffs."""
    session = get_object_or_404(CodeGenerationSession, id=session_id, owner=user)

    # Validate privacy and execution mode constraints
    mode = session.execution_mode.lower()
    if mode == "cloud_only" and not session.cloud_consent:
        raise CloudConsentRequiredError("Cloud consent is required for CLOUD_ONLY execution mode.")

    if not session.manifest_data or not session.manifest_data.get("files"):
        # Auto-plan if not yet planned
        session = plan_session_manifest(session_id, user)

    session.status = CodeGenerationSession.Status.GENERATING
    session.error_message = ""
    session.save(update_fields=["status", "error_message", "updated_at"])

    context = build_context_for_session(session)
    ws = get_workspace_for_project(str(session.project.id))
    router, _, _ = build_user_model_router(user, explicit_mode=session.execution_mode)
    engine = GenerationEngine(ws, router, preferred_model_id=session.model_id)

    manifest = FileManifest.model_validate(session.manifest_data)

    try:
        results = engine.generate_and_stage_files(
            manifest,
            context,
            str(session.id),
            is_cancelled=is_cancelled,
            on_file_progress=progress_callback,
        )

        with transaction.atomic():
            for res in results:
                GeneratedFileRecord.objects.update_or_create(
                    session=session,
                    path=res.path,
                    defaults={
                        "operation": res.operation.value,
                        "language": res.language,
                        "original_content": res.original_content,
                        "generated_content": res.content,
                        "original_hash": res.original_hash,
                        "generated_hash": res.generated_hash,
                        "diff_content": res.diff_content,
                        "added_lines": res.added_lines,
                        "removed_lines": res.removed_lines,
                        "is_valid": res.is_valid,
                        "validation_errors": res.validation_errors,
                        "status": "generated" if res.is_valid else "failed",
                    },
                )

            session.status = CodeGenerationSession.Status.READY_FOR_REVIEW
            session.save(update_fields=["status", "updated_at"])

    except InterruptedError:
        session.status = CodeGenerationSession.Status.CANCELLED
        session.error_message = "Generation was cancelled by user."
        session.save(update_fields=["status", "error_message", "updated_at"])
        raise
    except Exception as exc:
        session.status = CodeGenerationSession.Status.FAILED
        session.error_message = str(exc)
        session.save(update_fields=["status", "error_message", "updated_at"])
        raise

    return session


def approve_or_reject_session(
    session_id: str,
    user: Any,
    decision: str,
    notes: str = "",
) -> FileChangeApproval:
    """Step 3: Cryptographically binds exact content hashes to explicit user approval/rejection."""
    session = get_object_or_404(CodeGenerationSession, id=session_id, owner=user)

    if session.status not in (
        CodeGenerationSession.Status.READY_FOR_REVIEW,
        CodeGenerationSession.Status.GENERATED,
    ):
        raise ValidationError(
            {"session": f"Session cannot be approved in state '{session.status}'. Must be 'ready_for_review'."}
        )

    records = list(session.files.all())
    if not records:
        raise ValidationError({"session": "Session has no generated files to approve."})

    norm_decision = decision.strip().lower()
    if norm_decision not in ("approved", "rejected"):
        raise ValidationError({"decision": "Decision must be 'approved' or 'rejected'."})

    # Exact map of path -> generated_hash
    approved_hashes = {r.path: r.generated_hash for r in records}

    with transaction.atomic():
        approval, _ = FileChangeApproval.objects.update_or_create(
            session=session,
            defaults={
                "decision": norm_decision,
                "approved_by": user,
                "approved_hashes": approved_hashes,
                "decision_notes": notes,
            },
        )

        session.status = (
            CodeGenerationSession.Status.APPROVED
            if norm_decision == "approved"
            else CodeGenerationSession.Status.REJECTED
        )
        session.save(update_fields=["status", "updated_at"])

    return approval


def apply_session_changes(session_id: str, user: Any) -> FileApplicationResult:
    """
    Step 4: Applies approved changes to workspace with stale hash detection and compensation.
    Synchronizes applied files with ProjectFile database inventory.
    """
    session = get_object_or_404(CodeGenerationSession, id=session_id, owner=user)

    if session.status != CodeGenerationSession.Status.APPROVED:
        raise ApprovalRequiredError(
            f"Cannot apply changes: session is in state '{session.status}'. Explicit user approval is required."
        )

    approval = getattr(session, "approval", None)
    if not approval or approval.decision != "approved":
        raise ApprovalRequiredError("Approval record is missing or not approved.")

    records = list(session.files.all())
    staged_results = [
        GeneratedFileResult(
            path=r.path,
            operation=FileOperation(r.operation),
            language=r.language,
            content=r.generated_content,
            original_content=r.original_content,
            original_hash=r.original_hash,
            generated_hash=r.generated_hash,
            diff_content=r.diff_content,
            added_lines=r.added_lines,
            removed_lines=r.removed_lines,
            is_valid=r.is_valid,
            validation_errors=r.validation_errors,
        )
        for r in records
    ]

    approval_record = ApprovalRecord(
        generation_id=str(session.id),
        approved_by=str(user.id),
        approved_at=approval.created_at.isoformat(),
        file_hashes=approval.approved_hashes,
        decision=ApprovalDecision.APPROVED,
        decision_notes=approval.decision_notes,
    )

    ws = get_workspace_for_project(str(session.project.id))
    engine = GenerationEngine(ws)

    session.status = CodeGenerationSession.Status.APPLYING
    session.save(update_fields=["status", "updated_at"])

    # Create automatic pre-codegen checkpoint before applying changes
    try:
        from apps.vcs_hub.services import create_project_checkpoint
        create_project_checkpoint(
            project=session.project,
            user=user,
            trigger_reason="pre_codegen",
            message=f"Automatic checkpoint before applying code generation session {session.id}",
            associated_id=str(session.id),
        )
    except Exception as cp_err:
        logger.warning("Could not create pre-codegen checkpoint for session %s: %s", session.id, cp_err)

    try:
        result = engine.apply_approved_files(approval_record, staged_results)

        # Synchronize with ProjectFile database models
        with transaction.atomic():
            for item in staged_results:
                if item.path in result.applied_files:
                    ProjectFile.objects.update_or_create(
                        project=session.project,
                        path=item.path,
                        defaults={
                            "content": item.content,
                            "language": item.language,
                            "is_directory": False,
                        },
                    )

            # Update records to applied
            session.files.filter(path__in=result.applied_files).update(status="applied")
            session.status = CodeGenerationSession.Status.APPLIED
            session.applied_at = datetime.now(timezone.utc)
            session.save(update_fields=["status", "applied_at", "updated_at"])

            # Link and mark AgentTask as completed
            if session.task:
                session.task.status = "completed"
                session.task.save(update_fields=["status", "updated_at"])
            else:
                from apps.ai_hub.models import AgentTask
                clean_title = session.title.replace("CodeGen: ", "").strip()
                target_tasks = AgentTask.objects.filter(project=session.project)
                for at in target_tasks:
                    if clean_title and (clean_title in at.title or at.title in session.title):
                        at.status = "completed"
                        at.save(update_fields=["status", "updated_at"])
                        session.task = at
                        session.save(update_fields=["task"])
                        break

            # Create audit record
            WorkspaceOperationAudit.objects.create(
                session=session,
                project=session.project,
                user=user,
                operation_type="apply_generation",
                files_affected=result.applied_files,
                success=True,
                details={"applied_count": len(result.applied_files)},
            )

        return result

    except Exception as exc:
        session.status = CodeGenerationSession.Status.FAILED
        session.error_message = str(exc)
        session.save(update_fields=["status", "error_message", "updated_at"])

        WorkspaceOperationAudit.objects.create(
            session=session,
            project=session.project,
            user=user,
            operation_type="apply_generation_failed",
            files_affected=[],
            success=False,
            details={"error": str(exc)},
        )
        raise
