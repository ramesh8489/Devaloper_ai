"""Domain exceptions for Phase 7 Browser Automation and Preview."""

from __future__ import annotations


class BrowserEngineError(Exception):
    """Base exception for all browser automation errors."""


class BrowserLaunchError(BrowserEngineError):
    """Raised when browser process fails to launch."""


class BrowserTimeoutError(BrowserEngineError):
    """Raised when browser navigation or action times out."""


class ElementNotFoundError(BrowserEngineError):
    """Raised when target UI selector is not found in DOM."""


class InvalidPreviewURLError(BrowserEngineError):
    """Raised when preview URL is invalid or violates loopback isolation."""


class SessionConcurrencyError(BrowserEngineError):
    """Raised when parallel browser sessions violate the sequential single-session lock."""


class PreviewEngineError(Exception):
    """Base exception for application preview errors."""


class PortAllocationError(PreviewEngineError):
    """Raised when no safe loopback port is available."""


class PreviewLaunchError(PreviewEngineError):
    """Raised when application preview container fails to start."""


class PreviewHealthcheckError(PreviewEngineError):
    """Raised when preview application fails healthcheck probe."""

