"""Cloud and Local workspace boundaries & Docker execution security contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from pydantic import BaseModel, Field

from ai_engine.security.permission_manager import PermissionManager, WorkspaceBoundary


class WorkspaceFileEntry(BaseModel):
    path: str
    is_directory: bool = False
    size_bytes: int = 0
    language: str = "plaintext"


class BaseWorkspaceInterface(ABC):
    """Unified contract for both Cloud and Local workspaces."""

    mode: str

    @abstractmethod
    def list_files(self) -> list[WorkspaceFileEntry]:
        """List files visible inside the approved workspace scope."""

    @abstractmethod
    def read_file(self, relative_path: str) -> str:
        """Read a file inside the approved workspace scope."""


class CloudWorkspaceInterface(BaseWorkspaceInterface):
    """Cloud-hosted project workspace abstraction (Phase 1 storage-backed interface)."""

    mode = "cloud"

    def __init__(self, project_id: str, files: dict[str, str] | None = None) -> None:
        self.project_id = project_id
        self._files = files or {}

    def list_files(self) -> list[WorkspaceFileEntry]:
        return [
            WorkspaceFileEntry(path=path, size_bytes=len(content.encode("utf-8")))
            for path, content in sorted(self._files.items())
        ]

    def read_file(self, relative_path: str) -> str:
        if relative_path not in self._files:
            raise FileNotFoundError(f"Cloud workspace file not found: {relative_path}")
        return self._files[relative_path]

    def export_manifest(self) -> dict:
        return {
            "mode": self.mode,
            "project_id": self.project_id,
            "file_count": len(self._files),
            "files": sorted(self._files.keys()),
        }


class LocalWorkspaceInterface(BaseWorkspaceInterface):
    """
    Local computer workspace interface designed for Tauri 2 IPC + approved directory sandboxing.
    Never grants unrestricted filesystem access.
    """

    mode = "local"

    def __init__(self, approved_directory: Path, *, allow_write: bool = False) -> None:
        self.approved_directory = approved_directory.resolve()
        self.boundary = WorkspaceBoundary(
            approved_root=self.approved_directory,
            allow_write=allow_write,
            allow_command_execution=False,
            allow_cloud_code_upload=False,
            allowed_tools=frozenset({"read_file", "list_files"}),
        )
        self.permissions = PermissionManager(self.boundary)

    def list_files(self) -> list[WorkspaceFileEntry]:
        if not self.approved_directory.exists():
            return []
        entries: list[WorkspaceFileEntry] = []
        for item in sorted(self.approved_directory.rglob("*")):
            rel = item.relative_to(self.approved_directory).as_posix()
            # Skip sensitive or heavy directories by default
            if any(part in {".git", "node_modules", ".venv", "__pycache__"} for part in item.parts):
                continue
            entries.append(
                WorkspaceFileEntry(
                    path=rel,
                    is_directory=item.is_dir(),
                    size_bytes=item.stat().st_size if item.is_file() else 0,
                )
            )
        return entries

    def read_file(self, relative_path: str) -> str:
        safe_path = self.boundary.resolve_safe_path(relative_path)
        return safe_path.read_text(encoding="utf-8")


class DockerExecutionSpec(BaseModel):
    """
    Hardened container execution policy for future Phase 3/4 sandboxed runs.
    Enforces non-privileged containers, CPU/RAM limits, network isolation, and timeouts.
    """

    image: str
    command: list[str]
    workspace_mount_path: str
    read_only_root_fs: bool = True
    privileged: bool = False
    network_disabled: bool = True
    memory_limit_mb: int = Field(default=512, ge=64, le=4096)
    cpu_quota_cores: float = Field(default=1.0, ge=0.25, le=4.0)
    timeout_seconds: int = Field(default=60, ge=5, le=600)
    requires_user_approval: bool = True

    def to_docker_cli_args(self) -> list[str]:
        if self.privileged:
            raise ValueError("Privileged Docker containers are strictly prohibited in DevForge AI.")
        args = [
            "docker",
            "run",
            "--rm",
            "--security-opt=no-new-privileges:true",
            "--cap-drop=ALL",
            f"--memory={self.memory_limit_mb}m",
            f"--cpus={self.cpu_quota_cores}",
            "--pids-limit=128",
        ]
        if self.network_disabled:
            args.append("--network=none")
        if self.read_only_root_fs:
            args.append("--read-only")
        args.extend(["-v", f"{self.workspace_mount_path}:/workspace:rw", self.image, *self.command])
        return args

