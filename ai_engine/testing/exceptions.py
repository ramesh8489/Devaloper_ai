"""Domain exceptions for Phase 6 Testing and Debugging Engine."""

from __future__ import annotations


class TestingEngineError(Exception):
    """Base exception for testing and debugging failures."""


class FrameworkNotDetectedError(TestingEngineError):
    """Raised when no supported or recognizable test framework can be found."""


class UnsupportedFrameworkError(TestingEngineError):
    """Raised when a project uses an unapproved or unsupported test framework."""


class TestExecutionError(TestingEngineError):
    """Raised when test container execution encounters an unrecoverable failure."""


class AnalysisError(TestingEngineError):
    """Raised when AI failure analysis output is malformed or cannot be parsed."""


class RepairLimitExceededError(TestingEngineError):
    """Raised when maximum permitted repair proposals (default 3) for a session is exceeded."""


class FixApplicationBlockedError(TestingEngineError):
    """Raised when applying an unapproved fix or when target hashes are stale."""
