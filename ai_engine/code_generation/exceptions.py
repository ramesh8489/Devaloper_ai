"""Exceptions for Phase 4 Code Generation and Workspace Management."""

from __future__ import annotations


class CodeGenerationError(Exception):
    """Base exception for all code generation and workspace errors."""


class ManifestValidationError(CodeGenerationError):
    """Raised when a planned file manifest fails schema or safety checks."""


class WorkspaceBoundaryError(CodeGenerationError):
    """Raised when an operation attempts to escape the approved workspace root."""


class PathTraversalError(WorkspaceBoundaryError):
    """Raised when path traversal (e.g. '..') or absolute paths are detected."""


class UnsupportedFileTypeError(CodeGenerationError):
    """Raised when a file extension is not in the allowed source file whitelist."""


class DuplicatePathError(ManifestValidationError):
    """Raised when duplicate file paths exist in a single manifest."""


class SecretFileProtectedError(WorkspaceBoundaryError):
    """Raised when an operation attempts to modify a protected secret or config file."""


class FileSizeLimitExceededError(CodeGenerationError):
    """Raised when a file exceeds size limits for reading or writing."""


class StaleFileHashError(CodeGenerationError):
    """Raised when a target file was modified on disk after review/approval."""


class ApprovalRequiredError(CodeGenerationError):
    """Raised when attempting to apply unapproved or rejected file changes."""


class InvalidDiffError(CodeGenerationError):
    """Raised when diff generation or comparison fails."""


class FileApplicationError(CodeGenerationError):
    """Raised when applying file changes to workspace fails."""


class CompensationError(CodeGenerationError):
    """Raised when compensating/rolling back partially applied files fails."""

