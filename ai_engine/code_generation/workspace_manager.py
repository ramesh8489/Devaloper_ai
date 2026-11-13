"""Secure managed workspace manager enforcing directory containment, atomic writes, and file policies."""

from __future__ import annotations

import hashlib
import os
import posixpath
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Any

from ai_engine.code_generation.contracts import WorkspaceFileScan
from ai_engine.code_generation.exceptions import (
    FileSizeLimitExceededError,
    PathTraversalError,
    SecretFileProtectedError,
    UnsupportedFileTypeError,
    WorkspaceBoundaryError,
)

# Allowed file extensions for Phase 4 autonomous code generation
ALLOWED_EXTENSIONS = frozenset(
    {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".json",
        ".html",
        ".css",
        ".md",
        ".sql",
        ".toml",
        ".yaml",
        ".yml",
        ".txt",
        ".rs",
        ".cfg",
        ".ini",
        ".env.example",
    }
)

# Forbidden executable or script extensions in Phase 4
FORBIDDEN_EXTENSIONS = frozenset(
    {
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".bin",
        ".bat",
        ".cmd",
        ".sh",
        ".bash",
        ".vbs",
        ".ps1",
        ".msi",
        ".com",
        ".pif",
        ".scr",
    }
)

# Windows reserved device names
WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "COM1",
        "COM2",
        "COM3",
        "COM4",
        "COM5",
        "COM6",
        "COM7",
        "COM8",
        "COM9",
        "LPT1",
        "LPT2",
        "LPT3",
        "LPT4",
        "LPT5",
        "LPT6",
        "LPT7",
        "LPT8",
        "LPT9",
    }
)

# Secret file name patterns to strictly block
PROTECTED_SECRET_PATTERNS = [
    re.compile(r"^\.env(\.[a-zA-Z0-9_\-]+)?$", re.IGNORECASE),
    re.compile(r".*secret.*", re.IGNORECASE),
    re.compile(r".*credentials.*", re.IGNORECASE),
    re.compile(r".*private_key.*", re.IGNORECASE),
    re.compile(r".*id_rsa.*", re.IGNORECASE),
]

MAX_WRITE_BYTES = 512 * 1024  # 500 KB limit
MAX_READ_BYTES = 2 * 1024 * 1024  # 2 MB limit


def get_default_workspace_root() -> Path:
    """Returns the configured root directory for all managed project workspaces."""
    env_root = os.environ.get("DEVFORGE_WORKSPACE_ROOT")
    if env_root and env_root.strip():
        root = Path(env_root.strip()).resolve()
    else:
        # Default inside repository workspaces/ folder
        root = (Path(__file__).resolve().parent.parent.parent / "workspaces").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def compute_sha256(content: str | bytes) -> str:
    """Computes hexadecimal SHA-256 hash of string or bytes."""
    data = content.encode("utf-8") if isinstance(content, str) else content
    return hashlib.sha256(data).hexdigest()


class WorkspaceManager:
    """
    Manages safe filesystem interactions for a specific project within the
    managed DEVFORGE_WORKSPACE_ROOT boundary.
    """

    def __init__(self, project_id: str, workspace_root: Path | None = None) -> None:
        self.project_id = str(project_id).strip()
        if not self.project_id:
            raise WorkspaceBoundaryError("Project ID cannot be empty.")
        self.root = (workspace_root or get_default_workspace_root()).resolve()
        self.project_dir = (self.root / self.project_id).resolve()
        self.project_dir.mkdir(parents=True, exist_ok=True)

    @property
    def project_root(self) -> Path:
        """Alias for project_dir for execution and sandbox modules."""
        return self.project_dir

    def write_file(self, relative_path: str, content: str) -> str:
        """Convenience alias for write_file_atomic."""
        return self.write_file_atomic(relative_path, content)

    def sanitize_and_resolve_path(self, relative_path: str, *, allow_secret: bool = False) -> Path:
        """
        Validates and safely resolves a relative workspace path.
        Enforces containment, prevents traversal, blocks reserved names and forbidden extensions.
        """
        if not relative_path or "\x00" in relative_path:
            raise PathTraversalError("Invalid or empty file path.")

        # Normalize slashes
        clean_path = relative_path.replace("\\", "/").strip()
        if clean_path.startswith("/") or (len(clean_path) >= 2 and clean_path[1] == ":"):
            raise PathTraversalError("Absolute paths are forbidden inside workspace.")

        pure = PurePosixPath(posixpath.normpath(clean_path))
        if pure.parts and pure.parts[0] in ("..", "."):
            raise PathTraversalError("Path traversal outside project root is forbidden.")
        if ".." in pure.parts:
            raise PathTraversalError("Path traversal ('..') is forbidden.")

        # Check Windows reserved names in each component
        for part in pure.parts:
            stem = part.split(".")[0].upper()
            if stem in WINDOWS_RESERVED_NAMES:
                raise PathTraversalError(f"Windows reserved device name is forbidden: '{part}'")

        filename = pure.name
        suffix = pure.suffix.lower()

        # Check forbidden extensions
        if suffix in FORBIDDEN_EXTENSIONS:
            raise UnsupportedFileTypeError(
                f"Executable or binary extension '{suffix}' is strictly forbidden."
            )

        # Protected secrets check
        if not allow_secret:
            for pattern in PROTECTED_SECRET_PATTERNS:
                if pattern.match(filename) and filename != ".env.example":
                    raise SecretFileProtectedError(
                        f"Direct modification of protected configuration/secret file '{filename}' is blocked."
                    )

        # Check allowed extensions (if has extension)
        if suffix and suffix not in ALLOWED_EXTENSIONS and filename != ".env.example":
            raise UnsupportedFileTypeError(
                f"File extension '{suffix}' is not permitted in Phase 4. Allowed: {sorted(ALLOWED_EXTENSIONS)}"
            )

        # Prevent touching .git folder
        if any(p == ".git" for p in pure.parts):
            raise WorkspaceBoundaryError("Modification of '.git' repository metadata is forbidden in Phase 4.")

        target = (self.project_dir / pure).resolve()

        # Symlink & containment check
        try:
            target.relative_to(self.project_dir)
        except ValueError as exc:
            raise PathTraversalError(f"Path '{relative_path}' escapes project workspace root.") from exc

        return target

    def file_exists(self, relative_path: str) -> bool:
        """Checks if a file exists inside the project workspace."""
        try:
            target = self.sanitize_and_resolve_path(relative_path, allow_secret=True)
            return target.exists() and target.is_file()
        except Exception:
            return False

    def read_file(self, relative_path: str) -> str:
        """Reads file content from workspace enforcing size bounds."""
        target = self.sanitize_and_resolve_path(relative_path, allow_secret=True)
        if not target.exists():
            raise FileNotFoundError(f"File not found in workspace: '{relative_path}'")
        if not target.is_file():
            raise IsADirectoryError(f"Target is a directory, not a file: '{relative_path}'")

        stat = target.stat()
        if stat.st_size > MAX_READ_BYTES:
            raise FileSizeLimitExceededError(
                f"File size {stat.st_size} bytes exceeds read limit of {MAX_READ_BYTES} bytes."
            )

        return target.read_text(encoding="utf-8")

    def get_file_hash(self, relative_path: str) -> str:
        """Returns the SHA-256 hash of an existing workspace file, or empty string if absent."""
        if not self.file_exists(relative_path):
            return ""
        content = self.read_file(relative_path)
        return compute_sha256(content)

    def write_file_atomic(self, relative_path: str, content: str) -> str:
        """
        Safely writes content to target path atomically via a temp file in the same directory.
        Returns the SHA-256 checksum of written content.
        """
        target = self.sanitize_and_resolve_path(relative_path)
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_WRITE_BYTES:
            raise FileSizeLimitExceededError(
                f"Generated content length {len(encoded)} bytes exceeds write limit of {MAX_WRITE_BYTES} bytes."
            )

        target.parent.mkdir(parents=True, exist_ok=True)
        temp_file = target.parent / f".tmp_{target.name}_{os.getpid()}"
        try:
            temp_file.write_bytes(encoded)
            # Atomic replace
            os.replace(temp_file, target)
        except Exception as exc:
            if temp_file.exists():
                try:
                    temp_file.unlink()
                except OSError:
                    pass
            raise WorkspaceBoundaryError(f"Failed to write file '{relative_path}': {exc}") from exc

        return compute_sha256(encoded)

    def get_staging_dir(self, generation_id: str) -> Path:
        """Returns directory for staging generated files before user approval."""
        staging_dir = self.project_dir / ".devforge" / "staging" / str(generation_id)
        staging_dir.mkdir(parents=True, exist_ok=True)
        return staging_dir

    def stage_file(self, generation_id: str, relative_path: str, content: str) -> Path:
        """Saves a generated file into the staging area."""
        staging_dir = self.get_staging_dir(generation_id)
        # Store relative path structure inside staging directory
        pure = PurePosixPath(posixpath.normpath(relative_path.replace("\\", "/")))
        staged_target = staging_dir / pure
        staged_target.parent.mkdir(parents=True, exist_ok=True)
        staged_target.write_text(content, encoding="utf-8")
        return staged_target

    def get_backup_dir(self, generation_id: str) -> Path:
        """Returns directory for storing original file backups for compensation."""
        backup_dir = self.project_dir / ".devforge" / "backups" / str(generation_id)
        backup_dir.mkdir(parents=True, exist_ok=True)
        return backup_dir

    def list_files(self) -> list[WorkspaceFileScan]:
        """Scans and lists files currently in the project workspace (excluding .devforge and metadata)."""
        scanned: list[WorkspaceFileScan] = []
        if not self.project_dir.exists():
            return scanned

        for root, dirs, files in os.walk(self.project_dir):
            # Ignore hidden or internal dirs
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", "venv")]
            for f in sorted(files):
                if f.startswith("."):
                    continue
                full_path = Path(root) / f
                rel_path = full_path.relative_to(self.project_dir).as_posix()
                try:
                    size = full_path.stat().st_size
                    content = full_path.read_text(encoding="utf-8", errors="ignore")
                    sha = compute_sha256(content)
                    ext = full_path.suffix.lstrip(".").lower()
                    scanned.append(
                        WorkspaceFileScan(
                            path=rel_path,
                            size_bytes=size,
                            checksum_sha256=sha,
                            language=ext or "plaintext",
                        )
                    )
                except Exception:
                    continue
        return scanned

    def delete_workspace(self) -> None:
        """Removes the project workspace directory and all contained files."""
        if self.project_dir.exists():
            shutil.rmtree(self.project_dir, ignore_errors=True)
