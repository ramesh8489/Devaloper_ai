"""Security & permission boundary enforcement for AI agents and workspaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


class SecurityBoundaryError(PermissionError):
    """Raised when an operation attempts to cross an approved workspace or tool boundary."""


@dataclass(frozen=True)
class WorkspaceBoundary:
    """Enforces that all file operations remain inside an approved project root."""

    approved_root: Path
    allow_write: bool = False
    allow_command_execution: bool = False
    allow_cloud_code_upload: bool = False
    allowed_tools: frozenset[str] = field(default_factory=frozenset)

    def resolve_safe_path(self, relative_path: str) -> Path:
        if not relative_path or relative_path.strip() == "":
            raise SecurityBoundaryError("Empty path is not allowed.")

        candidate_raw = Path(relative_path)
        if candidate_raw.is_absolute():
            raise SecurityBoundaryError("Absolute filesystem paths are forbidden inside a workspace.")

        root_resolved = self.approved_root.resolve()
        target_resolved = (root_resolved / candidate_raw).resolve()
        try:
            target_resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise SecurityBoundaryError(
                f"Path traversal rejected: '{relative_path}' escapes approved directory."
            ) from exc
        return target_resolved


class PermissionManager:
    """Central policy evaluator for agent tool usage, file access, commands, and cloud privacy."""

    def __init__(self, boundary: WorkspaceBoundary) -> None:
        self.boundary = boundary

    def assert_tool_allowed(self, tool_name: str) -> None:
        if tool_name not in self.boundary.allowed_tools:
            raise SecurityBoundaryError(f"Tool '{tool_name}' is not permitted for this agent.")

    def assert_write_allowed(self, relative_path: str) -> Path:
        if not self.boundary.allow_write:
            raise SecurityBoundaryError("Write access is disabled for this workspace/agent.")
        return self.boundary.resolve_safe_path(relative_path)

    def assert_command_approved(self, command: str, *, user_approved: bool) -> None:
        if not self.boundary.allow_command_execution:
            raise SecurityBoundaryError("Command execution is disabled in this phase/environment.")
        if not user_approved:
            raise SecurityBoundaryError(
                f"Explicit user approval is required before executing command: {command}"
            )

    def assert_cloud_transfer_allowed(self, *, contains_private_code: bool, user_consent: bool) -> None:
        if contains_private_code and not (self.boundary.allow_cloud_code_upload and user_consent):
            raise SecurityBoundaryError(
                "Private source code cannot be sent to a cloud provider without explicit user consent."
            )

