"""Controlled patch and file application engine with compensation on failure."""

from __future__ import annotations

import logging
from typing import Any

from ai_engine.code_generation.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    FileApplicationResult,
    FileOperation,
    GeneratedFileResult,
)
from ai_engine.code_generation.exceptions import (
    ApprovalRequiredError,
    FileApplicationError,
    StaleFileHashError,
)
from ai_engine.code_generation.workspace_manager import WorkspaceManager, compute_sha256

logger = logging.getLogger(__name__)


class PatchApplier:
    """
    Applies user-approved code generation changes atomically to a project's
    managed workspace with stale hash detection and rollback compensation.
    """

    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace

    def apply_approved_generation(
        self,
        approval: ApprovalRecord,
        staged_files: list[GeneratedFileResult],
    ) -> FileApplicationResult:
        # 1. Verify approval status
        if approval.decision != ApprovalDecision.APPROVED:
            raise ApprovalRequiredError(
                f"Generation {approval.generation_id} cannot be applied: approval decision is '{approval.decision}'."
            )

        if not staged_files:
            return FileApplicationResult(applied_files=[], failed_files=[])

        # 2. Pre-flight verification: validate all hashes against current disk state
        for item in staged_files:
            # Verify approved hash matches staged generated hash
            approved_hash = approval.file_hashes.get(item.path)
            if not approved_hash or approved_hash != item.generated_hash:
                raise ApprovalRequiredError(
                    f"File '{item.path}' content hash does not match approved hash. Re-approval required."
                )

            # Check for stale disk state
            if self.workspace.file_exists(item.path):
                current_disk_hash = self.workspace.get_file_hash(item.path)
                if current_disk_hash != item.original_hash:
                    raise StaleFileHashError(
                        f"Target file '{item.path}' has changed on disk since the diff was reviewed. "
                        f"Expected {item.original_hash[:8]}, found {current_disk_hash[:8]}."
                    )
            elif item.operation == FileOperation.MODIFY:
                # Expected to exist for modification
                raise StaleFileHashError(
                    f"Target file '{item.path}' was expected for modification but no longer exists on disk."
                )

        # 3. Create backups for compensation
        original_backups: dict[str, str | None] = {}
        for item in staged_files:
            if self.workspace.file_exists(item.path):
                original_backups[item.path] = self.workspace.read_file(item.path)
            else:
                original_backups[item.path] = None  # Did not exist originally

        applied_files: list[str] = []
        try:
            for item in staged_files:
                self.workspace.write_file_atomic(item.path, item.content)
                applied_files.append(item.path)
        except Exception as exc:
            # 4. Partial failure occurred: trigger compensation rollback
            logger.error(
                "Failure while applying file generation %s. Rolling back applied files...",
                approval.generation_id,
                exc_info=True,
            )
            compensation_errors: list[str] = []
            for applied_path in reversed(applied_files):
                backup_content = original_backups.get(applied_path)
                try:
                    if backup_content is not None:
                        # Restore original content
                        self.workspace.write_file_atomic(applied_path, backup_content)
                    else:
                        # Newly created file: delete it
                        target = self.workspace.sanitize_and_resolve_path(applied_path)
                        if target.exists():
                            target.unlink()
                except Exception as comp_exc:
                    compensation_errors.append(f"Failed to compensate '{applied_path}': {comp_exc}")

            comp_msg = (
                f"Compensated {len(applied_files) - len(compensation_errors)} files."
                if not compensation_errors
                else f"Partial compensation failure: {'; '.join(compensation_errors)}"
            )
            raise FileApplicationError(
                f"Failed to apply file changes: {exc}. {comp_msg}"
            ) from exc

        return FileApplicationResult(
            applied_files=applied_files,
            failed_files=[],
            compensation_applied=False,
        )

