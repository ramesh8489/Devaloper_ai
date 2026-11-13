"""Domain exceptions for Phase 5 Secure Docker Container Execution."""

from __future__ import annotations


class ExecutionEngineError(Exception):
    """Base exception for all containerized execution errors."""


class DockerUnavailableError(ExecutionEngineError):
    """Raised when the Docker daemon is offline or Docker CLI is missing."""


class LinuxContainersUnsupportedError(ExecutionEngineError):
    """Raised when the connected Docker daemon does not run Linux containers."""


class SecurityValidationError(ExecutionEngineError):
    """Raised when an entry file, command, or argument violates security policies."""


class RuntimeImageNotAllowedError(SecurityValidationError):
    """Raised when an unallowlisted or arbitrary container image is requested."""


class ImageUnavailableError(ExecutionEngineError):
    """Raised when an approved allowlisted image has not yet been pulled locally."""


class CommandNotAllowedError(SecurityValidationError):
    """Raised when a command uses forbidden shell operators or unapproved executables."""


class ExecutionTimeoutError(ExecutionEngineError):
    """Raised when container execution exceeds the configured timeout threshold."""


class ExecutionCancelledError(ExecutionEngineError):
    """Raised when execution was cancelled by the user."""


class HostExecutionForbiddenError(SecurityValidationError):
    """
    CRITICAL: Raised when an attempt is made to fall back to executing project code
    directly on the host operating system. Host execution is strictly forbidden.
    """
