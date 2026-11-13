"""Master Generation Engine coordinating planning, generation, diffing, approval, and application."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from ai_engine.code_generation.code_generator import CodeGenerator
from ai_engine.code_generation.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    DiffResult,
    FileApplicationResult,
    FileManifest,
    FileOperation,
    GeneratedFileResult,
    GenerationSessionStatus,
)
from ai_engine.code_generation.diff_engine import DiffEngine
from ai_engine.code_generation.file_planner import FilePlanner
from ai_engine.code_generation.generation_context import GenerationContext
from ai_engine.code_generation.patch_applier import PatchApplier
from ai_engine.code_generation.workspace_manager import (
    WorkspaceManager,
    compute_sha256,
)
from ai_engine.router.model_router import ModelRouter

logger = logging.getLogger(__name__)


class GenerationEngine:
    """Coordinates the full autonomous code generation lifecycle for a workspace."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        router: ModelRouter | None = None,
        preferred_model_id: str = "qwen2.5-coder:1.5b",
    ) -> None:
        self.workspace = workspace
        self.router = router
        self.preferred_model_id = preferred_model_id
        self.planner = FilePlanner(workspace, router, preferred_model_id)
        self.generator = CodeGenerator(router, preferred_model_id)
        self.patch_applier = PatchApplier(workspace)

    def plan_manifest(self, context: GenerationContext) -> FileManifest:
        """Step 1: Analyzes task and blueprint to produce a validated FileManifest."""
        return self.planner.plan_files(context)

    def generate_and_stage_files(
        self,
        manifest: FileManifest,
        context: GenerationContext,
        generation_id: str,
        *,
        is_cancelled: Callable[[], bool] | None = None,
        on_file_progress: Callable[[int, int, str], None] | None = None,
    ) -> list[GeneratedFileResult]:
        """
        Step 2: Sequentially generates source files, calculates diffs, and writes to staging.
        """
        results: list[GeneratedFileResult] = []
        total = len(manifest.files)

        for idx, entry in enumerate(manifest.files, 1):
            if is_cancelled and is_cancelled():
                raise InterruptedError("Generation cancelled by user.")

            if on_file_progress:
                on_file_progress(idx, total, entry.path)

            original_content = ""
            original_hash = ""
            if self.workspace.file_exists(entry.path):
                original_content = self.workspace.read_file(entry.path)
                original_hash = compute_sha256(original_content)
                entry.operation = FileOperation.MODIFY
            else:
                entry.operation = FileOperation.CREATE

            # Generate content
            content, is_valid, validation_errors = self.generator.generate_file_content(
                entry,
                context,
                original_content,
                is_cancelled=is_cancelled,
            )

            generated_hash = compute_sha256(content)

            # Calculate unified diff
            diff_res: DiffResult = DiffEngine.generate_diff(
                entry.path,
                entry.operation,
                original_content,
                content,
            )

            # Stage generated file on disk in .devforge/staging/<generation_id>/
            self.workspace.stage_file(generation_id, entry.path, content)

            results.append(
                GeneratedFileResult(
                    path=entry.path,
                    operation=entry.operation,
                    language=entry.language,
                    content=content,
                    original_content=original_content,
                    original_hash=original_hash,
                    generated_hash=generated_hash,
                    diff_content=diff_res.unified_diff,
                    added_lines=diff_res.added_lines_count,
                    removed_lines=diff_res.removed_lines_count,
                    is_valid=is_valid,
                    validation_errors=validation_errors,
                )
            )

        return results

    def create_approval_record(
        self,
        generation_id: str,
        user_id: str,
        staged_files: list[GeneratedFileResult],
        decision: ApprovalDecision = ApprovalDecision.APPROVED,
        notes: str = "",
    ) -> ApprovalRecord:
        """Step 3: Creates cryptographically bound approval record tied to exact content hashes."""
        file_hashes = {f.path: f.generated_hash for f in staged_files}
        return ApprovalRecord(
            generation_id=generation_id,
            approved_by=user_id,
            approved_at=datetime.now(timezone.utc).isoformat(),
            file_hashes=file_hashes,
            decision=decision,
            decision_notes=notes,
        )

    def apply_approved_files(
        self,
        approval: ApprovalRecord,
        staged_files: list[GeneratedFileResult],
    ) -> FileApplicationResult:
        """Step 4: Applies approved changes to workspace with rollback compensation on failure."""
        return self.patch_applier.apply_approved_generation(approval, staged_files)

