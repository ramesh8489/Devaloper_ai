"""Custom domain exceptions for DevForge AI Version Control & Git Engine."""

from __future__ import annotations


class VCSError(Exception):
    """Base exception for all VCS / Git operations."""


class GitNotInstalledError(VCSError):
    """Raised when git executable is not available on the host system."""


class GitRepositoryNotFoundError(VCSError):
    """Raised when a workspace path is not an initialized Git repository."""


class GitUnsafeCommandError(VCSError):
    """Raised when an unsafe Git command or argument is detected."""


class DirtyWorkingTreeError(VCSError):
    """Raised when an operation cannot proceed due to uncommitted working tree changes."""


class InvalidCheckpointError(VCSError):
    """Raised when a checkpoint reference, commit hash, or tag is invalid or missing."""


class RollbackFailedError(VCSError):
    """Raised when rollback or restoration operation fails."""


class SecretFileProtectedError(VCSError):
    """Raised when a git operation attempts to track or commit protected secret files."""


class CrossProjectAccessError(VCSError):
    """Raised when cross-project or cross-user git access is attempted."""

