"""Debugging workflow coordinator enforcing repair loop bounds, user approvals, and re-verification."""

from __future__ import annotations

import logging
from typing import Any

from ai_engine.code_generation.workspace_manager import WorkspaceManager, compute_sha256
from ai_engine.testing.contracts import (
    DebuggingSessionStatus,
    RepairProposalDoc,
    RepairProposalStatus,
)
from ai_engine.testing.exceptions import (
    FixApplicationBlockedError,
    RepairLimitExceededError,
)

logger = logging.getLogger(__name__)

DEFAULT_MAX_REPAIR_ATTEMPTS = 3


class DebuggingCoordinator:
    """Manages iterative debugging sessions and prevents uncontrolled recursive repair loops."""

    @classmethod
    def verify_attempt_limit(cls, current_attempts: int, max_attempts: int = DEFAULT_MAX_REPAIR_ATTEMPTS) -> None:
        """Enforces that the maximum repair limit is not exceeded."""
        if current_attempts >= max_attempts:
            raise RepairLimitExceededError(
                f"Maximum repair attempts limit of {max_attempts} has been reached for this debugging session. "
                "Automated repair loops are strictly bounded to prevent infinite thrashing."
            )

    @classmethod
    def apply_approved_repair(
        cls,
        workspace: WorkspaceManager,
        proposal_changes: list[dict[str, Any]],
        approved_hashes: dict[str, str],
    ) -> list[str]:
        """
        Validates cryptographic hashes and atomically applies approved file repairs to disk.
        Bypassing user approval or applying stale files is strictly forbidden.
        """
        applied_files: list[str] = []

        # 1. Pre-flight verification
        for item in proposal_changes:
            path = item["path"]
            proposed_content = item["content"]
            expected_hash = item.get("proposed_hash") or compute_sha256(proposed_content)

            # Verify that hash in approved_hashes matches
            approved_hash = approved_hashes.get(path)
            if not approved_hash or approved_hash != expected_hash:
                raise FixApplicationBlockedError(
                    f"File '{path}' does not have matching user approval hash. Expected {expected_hash[:8]}."
                )

            # Check that current file on disk has not changed unexpectedly since review
            if workspace.file_exists(path):
                current_hash = workspace.get_file_hash(path)
                expected_orig = item.get("original_hash")
                if expected_orig and current_hash != expected_orig:
                    raise FixApplicationBlockedError(
                        f"Target file '{path}' has changed on disk since the diff was reviewed. "
                        f"Expected {expected_orig[:8]}, found {current_hash[:8]}."
                    )

        # 2. Atomic writes with backup
        original_backups: dict[str, str] = {}
        for item in proposal_changes:
            path = item["path"]
            if workspace.file_exists(path):
                original_backups[path] = workspace.read_file(path)

        try:
            for item in proposal_changes:
                path = item["path"]
                content = item["content"]
                workspace.write_file_atomic(path, content)
                applied_files.append(path)
        except Exception as exc:
            logger.error("Failed to apply repair; performing rollback compensation: %s", exc)
            for path, backup in original_backups.items():
                try:
                    workspace.write_file_atomic(path, backup)
                except Exception:
                    pass
            raise FixApplicationBlockedError(f"Failed to apply repair patch: {exc}") from exc

        return applied_files
