"""Base provider abstractions and data contracts for DevForge AI Engine."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, Field


class ProviderType(str, Enum):
    OLLAMA = "ollama"
    CLOUD_OPENAI_COMPATIBLE = "openai_compatible"
    CLOUD_ANTHROPIC = "anthropic"
    CLOUD_GEMINI = "gemini"


class AIExecutionMode(str, Enum):
    LOCAL_ONLY = "local_only"
    CLOUD_ONLY = "cloud_only"
    HYBRID = "hybrid"


class ProviderError(Exception):
    """Base exception for LLM provider failures."""

    def __init__(self, message: str, *, code: str = "provider_error", retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


class ProviderNotConfiguredError(ProviderError):
    """Raised when no valid model or provider endpoint/credential is configured."""

    def __init__(self, message: str = "No AI model provider is configured.") -> None:
        super().__init__(message, code="provider_not_configured", retryable=False)


class ProviderTimeoutError(ProviderError):
    """Raised when an AI provider request times out."""

    def __init__(self, message: str = "AI provider request timed out.") -> None:
        super().__init__(message, code="provider_timeout", retryable=True)


class RateLimitError(ProviderError):
    """Raised when a provider returns HTTP 429 or quota exhaustion."""

    def __init__(self, message: str = "AI provider rate limit exceeded.") -> None:
        super().__init__(message, code="rate_limited", retryable=True)


class CloudConsentRequiredError(ProviderError):
    """Raised when private code transmission to a cloud LLM lacks explicit consent."""

    def __init__(
        self,
        message: str = (
            "Explicit user consent is required before sending private project code "
            "to an external cloud provider."
        ),
    ) -> None:
        super().__init__(message, code="cloud_consent_required", retryable=False)


class PrivacyInvariantError(ProviderError):
    """Raised when an operation violates local-only privacy boundaries."""

    def __init__(
        self,
        message: str = "Operation violates privacy boundary: cloud access blocked in LOCAL_ONLY mode.",
    ) -> None:
        super().__init__(message, code="privacy_invariant_violation", retryable=False)



class ProviderConfig(BaseModel):
    """Runtime configuration passed to a provider adapter (never log api_key)."""

    provider_id: str
    name: str
    provider_type: ProviderType
    base_url: str = ""
    api_key: str | None = Field(default=None, repr=False)
    timeout_seconds: float = Field(default=60.0, ge=1.0, le=600.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    is_local: bool = True
    cloud_code_consent: bool = False
    extra_headers: dict[str, str] = Field(default_factory=dict)


class ModelInfo(BaseModel):
    """Metadata describing a model exposed by a provider."""

    model_id: str
    display_name: str
    provider_id: str
    context_window: int = 8192
    supports_tools: bool = False
    is_local: bool = True
    available: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class HealthCheckResult(BaseModel):
    """Outcome of a provider health/connectivity check."""

    provider_id: str
    healthy: bool
    status: str
    detail: str
    latency_ms: float | None = None
    models_detected: int = 0


class ChatMessage(BaseModel):
    role: str  # "system" | "user" | "assistant" | "tool"
    content: str


class GenerationRequest(BaseModel):
    """Normalized inference request independent of vendor SDKs."""

    model_id: str
    messages: list[ChatMessage]
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=1, le=65536)
    contains_private_code: bool = False
    cloud_consent_granted: bool = False
    context_summary: str | None = None
    stream: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class UsageStats(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class GenerationResponse(BaseModel):
    """Normalized inference response."""

    provider_id: str
    model_id: str
    content: str
    usage: UsageStats = Field(default_factory=UsageStats)
    latency_ms: float = 0.0
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class StreamChunk(BaseModel):
    """Normalized chunk emitted during streaming chat/generation."""

    delta: str = ""
    done: bool = False
    model_id: str = ""
    provider_id: str = ""
    usage: UsageStats | None = None
    finish_reason: str | None = None
    error: str | None = None


class BaseLLMProvider(ABC):
    """Abstract interface all local and cloud LLM adapters must implement."""

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    @abstractmethod
    def health_check(self) -> HealthCheckResult:
        """Verify connectivity to the configured provider endpoint."""

    @abstractmethod
    def list_models(self) -> list[ModelInfo]:
        """Discover models available on this provider."""

    @abstractmethod
    def is_model_available(self, model_id: str) -> bool:
        """Return True if the requested model is currently reachable/pulled."""

    @abstractmethod
    def generate(
        self,
        request: GenerationRequest,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> GenerationResponse:
        """Execute a synchronous chat completion against the provider."""

    @abstractmethod
    def generate_stream(self, request: GenerationRequest) -> Iterator[StreamChunk]:
        """Execute a streaming chat completion yielding token chunks."""
