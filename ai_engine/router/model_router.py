"""Model router supporting configurable selection, fallback, and usage tracking."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ai_engine.providers.base import (
    BaseLLMProvider,
    CloudConsentRequiredError,
    GenerationRequest,
    GenerationResponse,
    ProviderConfig,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderType,
)
from ai_engine.providers.cloud_provider import CloudLLMProvider
from ai_engine.providers.ollama_provider import OllamaProvider

UsageRecorder = Callable[[str, str, GenerationResponse], None]


@dataclass(frozen=True)
class RouteCandidate:
    provider_id: str
    model_id: str
    priority: int = 0


def build_provider(config: ProviderConfig) -> BaseLLMProvider:
    if config.provider_type == ProviderType.OLLAMA:
        return OllamaProvider(config)
    return CloudLLMProvider(config)


class ModelRouter:
    """Routes inference requests across configured local and cloud providers with fallback."""

    def __init__(
        self,
        providers: dict[str, BaseLLMProvider] | None = None,
        usage_recorder: UsageRecorder | None = None,
    ) -> None:
        self._providers: dict[str, BaseLLMProvider] = providers or {}
        self._usage_recorder = usage_recorder

    def register_provider(self, provider: BaseLLMProvider) -> None:
        self._providers[provider.config.provider_id] = provider

    def get_provider(self, provider_id: str) -> BaseLLMProvider | None:
        return self._providers.get(provider_id)

    def list_providers(self) -> list[BaseLLMProvider]:
        return list(self._providers.values())

    def route_and_generate(
        self,
        request: GenerationRequest,
        candidates: list[RouteCandidate],
    ) -> GenerationResponse:
        if not self._providers or not candidates:
            raise ProviderNotConfiguredError(
                "No AI model or provider is configured. Connect a local Ollama server "
                "or add a cloud provider in Model Providers before running AI inference."
            )

        ordered = sorted(candidates, key=lambda c: c.priority)
        errors: list[str] = []

        for candidate in ordered:
            provider = self._providers.get(candidate.provider_id)
            if provider is None:
                errors.append(f"Provider '{candidate.provider_id}' is not registered.")
                continue

            routed_request = request.model_copy(update={"model_id": candidate.model_id})
            try:
                response = provider.generate(routed_request)
                if self._usage_recorder is not None:
                    self._usage_recorder(candidate.provider_id, candidate.model_id, response)
                return response
            except CloudConsentRequiredError:
                # Never silently fall through a privacy consent violation.
                raise
            except ProviderError as exc:
                errors.append(f"{candidate.provider_id}/{candidate.model_id}: {exc.message}")

        raise ProviderError(
            "All configured model routes failed: " + "; ".join(errors),
            code="all_routes_failed",
            retryable=True,
        )

