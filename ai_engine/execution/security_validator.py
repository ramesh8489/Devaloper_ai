"""Strict command, argument, and entry file validator enforcing sandbox boundaries."""

from __future__ import annotations

import posixpath
import re
from pathlib import PurePosixPath
from typing import Any

from ai_engine.code_generation.workspace_manager import (
    PROTECTED_SECRET_PATTERNS,
    WINDOWS_RESERVED_NAMES,
    WorkspaceManager,
)
from ai_engine.execution.contracts import RuntimeSpec
from ai_engine.execution.exceptions import (
    CommandNotAllowedError,
    SecurityValidationError,
)

# Forbidden shell chaining, redirection, or injection characters
FORBIDDEN_COMMAND_PATTERNS = [
    re.compile(r"[;&|`$<>]"),
    re.compile(r"\$\(.*?\)", re.DOTALL),
    re.compile(r"\b(?:sudo|su|chmod|chown|curl|wget|nc|ncat|netcat|nmap)\b", re.IGNORECASE),
    re.compile(r"\b(?:sh|bash|zsh|dash|powershell|cmd)\s+-c\b", re.IGNORECASE),
]


class ExecutionSecurityValidator:
    """Validates runtime, entry file, and command arguments against strict sandbox policies."""

    @classmethod
    def validate_entry_file(
        cls,
        workspace: WorkspaceManager,
        runtime_spec: RuntimeSpec,
        entry_file: str,
    ) -> str:
        """
        Validates that the target entry file is safe, exists in the project workspace,
        has an allowed extension, and is NOT an unapproved staged file.
        """
        if not entry_file or "\x00" in entry_file:
            raise SecurityValidationError("Invalid or empty entry file path.")

        clean_path = entry_file.replace("\\", "/").strip()
        if clean_path.startswith("/") or (len(clean_path) >= 2 and clean_path[1] == ":"):
            raise SecurityValidationError("Absolute paths are forbidden as entry files.")

        pure = PurePosixPath(posixpath.normpath(clean_path))
        if pure.parts and pure.parts[0] in ("..", "."):
            raise SecurityValidationError("Path traversal outside project root is forbidden.")
        if ".." in pure.parts:
            raise SecurityValidationError("Path traversal ('..') is forbidden in entry files.")

        # Check Windows reserved names
        for part in pure.parts:
            stem = part.split(".")[0].upper()
            if stem in WINDOWS_RESERVED_NAMES:
                raise SecurityValidationError(f"Windows reserved device name is forbidden: '{part}'")

        # Phase 4 Safety Check: Must NOT target unapproved staged code
        if any(part == "staging" for part in pure.parts) or any(part == ".devforge" for part in pure.parts):
            raise SecurityValidationError(
                "Executing unapproved staged files in '.devforge/staging/' is strictly prohibited. "
                "Generated code must be explicitly approved and applied before execution."
            )

        # Secret file check
        filename = pure.name
        for pattern in PROTECTED_SECRET_PATTERNS:
            if pattern.match(filename) and filename != ".env.example":
                raise SecurityValidationError(f"Executing protected secret file '{filename}' is forbidden.")

        # Check extension against runtime spec
        suffix = pure.suffix.lower()
        if runtime_spec.allowed_extensions and suffix not in runtime_spec.allowed_extensions:
            raise SecurityValidationError(
                f"File extension '{suffix}' is not supported by runtime '{runtime_spec.display_name}'. "
                f"Allowed: {runtime_spec.allowed_extensions}"
            )

        # Verify file exists on disk in approved workspace
        if not workspace.file_exists(clean_path):
            raise FileNotFoundError(
                f"Entry file '{clean_path}' does not exist in project workspace. "
                "Ensure generated files are approved and applied before executing."
            )

        return clean_path

    @classmethod
    def validate_command_args(cls, args: list[str]) -> list[str]:
        """Validates that argument tokens contain no shell injection operators."""
        if not isinstance(args, list):
            raise CommandNotAllowedError("Command arguments must be a structured list of strings.")

        sanitized: list[str] = []
        for arg in args:
            arg_str = str(arg).strip()
            if not arg_str:
                continue

            for pattern in FORBIDDEN_COMMAND_PATTERNS:
                if pattern.search(arg_str):
                    raise CommandNotAllowedError(
                        f"Forbidden shell operator or command detected in argument: '{arg_str}'"
                    )
            sanitized.append(arg_str)

        return sanitized
